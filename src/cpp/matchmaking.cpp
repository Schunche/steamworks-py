// ISteamMatchmakingServers and its *Response interfaces.
//
// In C++ you subclass ISteamMatchmaking*Response and pass a pointer. Here you pass any Python object
// that has the methods of that interface (see the base classes in steamworks/_matchmaking.py).
// A small C++ adapter keeps the object alive while the request is pending and forwards each response
// to Python from SteamAPI_RunCallbacks() (never on a Steam thread).
#include "common.h"

#include <functional>
#include <memory>
#include <mutex>

void swpy_post(std::function<void()> fn);  // hooks.cpp

namespace {

using Handle = uintptr_t;  // HServerListRequest as a Python int

std::mutex g_mutex;
std::unordered_map<Handle, std::shared_ptr<void>> g_requests;  // list requests and queries by handle
std::unordered_map<Handle, std::shared_ptr<void>> g_queries;

void keep(std::unordered_map<Handle, std::shared_ptr<void>> &m, Handle h, std::shared_ptr<void> a) {
    std::lock_guard<std::mutex> lock(g_mutex);
    m[h] = std::move(a);
}

void drop(std::unordered_map<Handle, std::shared_ptr<void>> &m, Handle h) {
    std::shared_ptr<void> dying;
    {
        std::lock_guard<std::mutex> lock(g_mutex);
        auto it = m.find(h);
        if (it == m.end()) return;
        dying = std::move(it->second);
        m.erase(it);
    }
}

// Call obj.name(*args) if it exists.
template <class... A>
void call_py(const nb::object &obj, const char *name, A &&...args) {
    if (!obj.is_valid() || !nb::hasattr(obj, name)) return;
    obj.attr(name)(std::forward<A>(args)...);
}

struct ListAdapter : ISteamMatchmakingServerListResponse {
    nb::object obj;
    explicit ListAdapter(nb::object o) : obj(std::move(o)) {}
    void ServerResponded(HServerListRequest r, int i) override {
        swpy_post([this, r, i] { call_py(obj, "ServerResponded", (Handle)r, i); });
    }
    void ServerFailedToRespond(HServerListRequest r, int i) override {
        swpy_post([this, r, i] { call_py(obj, "ServerFailedToRespond", (Handle)r, i); });
    }
    void RefreshComplete(HServerListRequest r, EMatchMakingServerResponse resp) override {
        swpy_post([this, r, resp] { call_py(obj, "RefreshComplete", (Handle)r, resp); });
    }
};

// Query adapters release themselves once the query completes or fails.
struct PingAdapter : ISteamMatchmakingPingResponse {
    nb::object obj;
    Handle query = 0;
    explicit PingAdapter(nb::object o) : obj(std::move(o)) {}
    void ServerResponded(gameserveritem_t &server) override {
        gameserveritem_t copy = server;
        swpy_post([this, copy] {
            auto self = obj;  // keep alive past drop()
            Handle q = query;
            call_py(self, "ServerResponded", copy);
            drop(g_queries, q);
        });
    }
    void ServerFailedToRespond() override {
        swpy_post([this] {
            auto self = obj;
            Handle q = query;
            call_py(self, "ServerFailedToRespond");
            drop(g_queries, q);
        });
    }
};

struct PlayersAdapter : ISteamMatchmakingPlayersResponse {
    nb::object obj;
    Handle query = 0;
    explicit PlayersAdapter(nb::object o) : obj(std::move(o)) {}
    void AddPlayerToList(const char *name, int score, float played) override {
        std::string n = name ? name : "";
        swpy_post([this, n, score, played] { call_py(obj, "AddPlayerToList", n, score, played); });
    }
    void PlayersFailedToRespond() override {
        swpy_post([this] {
            auto self = obj;
            Handle q = query;
            call_py(self, "PlayersFailedToRespond");
            drop(g_queries, q);
        });
    }
    void PlayersRefreshComplete() override {
        swpy_post([this] {
            auto self = obj;
            Handle q = query;
            call_py(self, "PlayersRefreshComplete");
            drop(g_queries, q);
        });
    }
};

struct RulesAdapter : ISteamMatchmakingRulesResponse {
    nb::object obj;
    Handle query = 0;
    explicit RulesAdapter(nb::object o) : obj(std::move(o)) {}
    void RulesResponded(const char *rule, const char *value) override {
        std::string r = rule ? rule : "", v = value ? value : "";
        swpy_post([this, r, v] { call_py(obj, "RulesResponded", r, v); });
    }
    void RulesFailedToRespond() override {
        swpy_post([this] {
            auto self = obj;
            Handle q = query;
            call_py(self, "RulesFailedToRespond");
            drop(g_queries, q);
        });
    }
    void RulesRefreshComplete() override {
        swpy_post([this] {
            auto self = obj;
            Handle q = query;
            call_py(self, "RulesRefreshComplete");
            drop(g_queries, q);
        });
    }
};

struct FriendsAdapter : ISteamMatchmakingServerFriendsResponse {
    nb::object obj;
    Handle query = 0;
    explicit FriendsAdapter(nb::object o) : obj(std::move(o)) {}
    void AddFriendToList(CSteamID id, const char *name, bool connected) override {
        std::string n = name ? name : "";
        swpy_post([this, id, n, connected] { call_py(obj, "AddFriendToList", id, n, connected); });
    }
    void FriendsFailedToRespond() override {
        swpy_post([this] {
            auto self = obj;
            Handle q = query;
            call_py(self, "FriendsFailedToRespond");
            drop(g_queries, q);
        });
    }
    void FriendsRefreshComplete() override {
        swpy_post([this] {
            auto self = obj;
            Handle q = query;
            call_py(self, "FriendsRefreshComplete");
            drop(g_queries, q);
        });
    }
};

using Filters = std::vector<MatchMakingKeyValuePair_t>;

template <class Fn>
Handle request_list(Fn fn, nb::object response) {
    auto adapter = std::make_shared<ListAdapter>(response);
    HServerListRequest h = fn(adapter.get());
    if (h) keep(g_requests, (Handle)h, adapter);
    return (Handle)h;
}

template <class A, class Fn>
int run_query(Fn fn, nb::object response) {
    auto adapter = std::make_shared<A>(response);
    HServerQuery q = fn(adapter.get());
    if (q != HSERVERQUERY_INVALID) {
        adapter->query = (Handle)q;
        keep(g_queries, (Handle)q, adapter);
    }
    return q;
}

}  // namespace

void swpy_bind_matchmaking(nb::module_ &) {
    using S = ISteamMatchmakingServers;
    auto cls = nb::borrow<nb::class_<S>>(nb::type<S>());

    auto filtered = [](auto member) {
        return [member](S &self, AppId_t iApp, Filters filters, nb::object response) {
            std::vector<MatchMakingKeyValuePair_t *> ptrs;
            for (auto &f : filters) ptrs.push_back(&f);
            return request_list(
                [&](ISteamMatchmakingServerListResponse *r) {
                    return (self.*member)(iApp, ptrs.empty() ? nullptr : ptrs.data(), (uint32)ptrs.size(), r);
                },
                response);
        };
    };
    const char *doc = "filters: list of MatchMakingKeyValuePair_t. response: object with ServerResponded(hRequest, iServer), "
                      "ServerFailedToRespond(hRequest, iServer) and RefreshComplete(hRequest, response) methods. "
                      "Returns the request handle as an int.";
    cls.def("RequestInternetServerList", filtered(&S::RequestInternetServerList), nb::arg("iApp"),
            nb::arg("ppchFilters"), nb::arg("pRequestServersResponse"), doc)
        .def("RequestFriendsServerList", filtered(&S::RequestFriendsServerList), nb::arg("iApp"),
             nb::arg("ppchFilters"), nb::arg("pRequestServersResponse"), doc)
        .def("RequestFavoritesServerList", filtered(&S::RequestFavoritesServerList), nb::arg("iApp"),
             nb::arg("ppchFilters"), nb::arg("pRequestServersResponse"), doc)
        .def("RequestHistoryServerList", filtered(&S::RequestHistoryServerList), nb::arg("iApp"),
             nb::arg("ppchFilters"), nb::arg("pRequestServersResponse"), doc)
        .def("RequestSpectatorServerList", filtered(&S::RequestSpectatorServerList), nb::arg("iApp"),
             nb::arg("ppchFilters"), nb::arg("pRequestServersResponse"), doc)
        .def("RequestLANServerList", [](S &self, AppId_t iApp, nb::object response) {
            return request_list([&](ISteamMatchmakingServerListResponse *r) { return self.RequestLANServerList(iApp, r); },
                                response);
        }, nb::arg("iApp"), nb::arg("pRequestServersResponse"))
        .def("ReleaseRequest", [](S &self, Handle h) {
            self.ReleaseRequest((HServerListRequest)h);
            drop(g_requests, h);
        }, nb::arg("hServerListRequest"))
        .def("GetServerDetails", [](S &self, Handle h, int iServer) {
            gameserveritem_t *d = self.GetServerDetails((HServerListRequest)h, iServer);
            std::optional<gameserveritem_t> out;
            if (d) out = *d;
            return out;
        }, nb::arg("hRequest"), nb::arg("iServer"), "Returns a copy of the server details, or None.")
        .def("CancelQuery", [](S &self, Handle h) { self.CancelQuery((HServerListRequest)h); }, nb::arg("hRequest"))
        .def("RefreshQuery", [](S &self, Handle h) { self.RefreshQuery((HServerListRequest)h); }, nb::arg("hRequest"))
        .def("IsRefreshing", [](S &self, Handle h) { return self.IsRefreshing((HServerListRequest)h); },
             nb::arg("hRequest"))
        .def("GetServerCount", [](S &self, Handle h) { return self.GetServerCount((HServerListRequest)h); },
             nb::arg("hRequest"))
        .def("RefreshServer", [](S &self, Handle h, int i) { self.RefreshServer((HServerListRequest)h, i); },
             nb::arg("hRequest"), nb::arg("iServer"))
        .def("PingServer", [](S &self, uint32 ip, uint16 port, nb::object response) {
            return run_query<PingAdapter>(
                [&](ISteamMatchmakingPingResponse *r) { return self.PingServer(ip, port, r); }, response);
        }, nb::arg("unIP"), nb::arg("usPort"), nb::arg("pRequestServersResponse"))
        .def("PlayerDetails", [](S &self, uint32 ip, uint16 port, nb::object response) {
            return run_query<PlayersAdapter>(
                [&](ISteamMatchmakingPlayersResponse *r) { return self.PlayerDetails(ip, port, r); }, response);
        }, nb::arg("unIP"), nb::arg("usPort"), nb::arg("pRequestServersResponse"))
        .def("ServerRules", [](S &self, uint32 ip, uint16 port, nb::object response) {
            return run_query<RulesAdapter>(
                [&](ISteamMatchmakingRulesResponse *r) { return self.ServerRules(ip, port, r); }, response);
        }, nb::arg("unIP"), nb::arg("usPort"), nb::arg("pRequestServersResponse"))
        .def("ServerFriends", [](S &self, uint32 ip, uint16 port, nb::object response) {
            return run_query<FriendsAdapter>(
                [&](ISteamMatchmakingServerFriendsResponse *r) { return self.ServerFriends(ip, port, r); }, response);
        }, nb::arg("unIP"), nb::arg("usPort"), nb::arg("pRequestServersResponse"))
        .def("CancelServerQuery", [](S &self, int q) {
            self.CancelServerQuery(q);
            drop(g_queries, (Handle)q);
        }, nb::arg("hServerQuery"));
}

void swpy_clear_matchmaking() {
    std::lock_guard<std::mutex> lock(g_mutex);
    g_requests.clear();
    g_queries.clear();
}
