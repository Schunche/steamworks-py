// Function-pointer hooks and struct out-params that the generator does not bind.
//
// Steam may invoke these hooks on its own threads, where taking the GIL can deadlock with the
// main thread. So each trampoline only copies its arguments and queues them; the Python handler
// runs on the thread that calls SteamAPI_RunCallbacks(), like every other callback.
#include "common.h"

#include <deque>
#include <functional>
#include <mutex>

namespace {

std::mutex g_mutex;
std::deque<std::function<void()>> g_posted;  // run with the GIL held

void post(std::function<void()> fn) {
    std::lock_guard<std::mutex> lock(g_mutex);
    g_posted.push_back(std::move(fn));
    if (g_posted.size() > 10000) g_posted.pop_front();  // never grow without bound
}

// One slot per hook. Only touched with the GIL held.
enum Slot { kWarning, kInputEvent, kDebug, kConn, kAuth, kRelay, kFakeIP, kSessReq, kSessFail, kSlots };
nb::object g_handler[kSlots];

void call(Slot s, nb::handle arg) {
    if (!g_handler[s].is_valid()) return;
    g_handler[s](arg);
}

nb::object set_handler(Slot s, nb::object fn) {
    if (!fn.is_none() && !PyCallable_Check(fn.ptr())) throw nb::type_error("handler must be callable or None");
    g_handler[s] = fn.is_none() ? nb::object() : fn;
    return fn;
}

// --- trampolines (any thread: copy, queue, return)

void S_CALLTYPE warning_tramp(int severity, const char *msg) {
    std::string text = msg ? msg : "";
    post([severity, text] {
        if (g_handler[kWarning].is_valid()) g_handler[kWarning](severity, text);
    });
}

void input_event_tramp(SteamInputActionEvent_t *ev) {
    if (!ev) return;
    SteamInputActionEvent_t copy = *ev;
    post([copy] { call(kInputEvent, nb::cast(copy)); });
}

void debug_tramp(ESteamNetworkingSocketsDebugOutputType type, const char *msg) {
    std::string text = msg ? msg : "";
    post([type, text] {
        if (g_handler[kDebug].is_valid()) g_handler[kDebug](type, text);
    });
}

template <Slot S, class T>
void net_tramp(T *p) {
    if (!p) return;
    T copy = *p;
    post([copy] {
        if (g_handler[S].is_valid()) g_handler[S](swpy_convert(T::k_iCallback, &copy, sizeof(copy)));
    });
}

template <class T>
nb::object out_struct(T &v) {
    return swpy_convert(T::k_iCallback, &v, sizeof(v));
}

}  // namespace

void swpy_post(std::function<void()> fn) { post(std::move(fn)); }

void swpy_clear_hooks() {
    swpy_clear_matchmaking();
    for (auto &h : g_handler) h = nb::object();
    std::lock_guard<std::mutex> lock(g_mutex);
    g_posted.clear();
}

void swpy_drain_posted() {
    for (;;) {
        std::function<void()> fn;
        {
            std::lock_guard<std::mutex> lock(g_mutex);
            if (g_posted.empty()) return;
            fn = std::move(g_posted.front());
            g_posted.pop_front();
        }
        try {
            fn();
        } catch (nb::python_error &e) {
            e.restore();
            PyErr_WriteUnraisable(nullptr);
        }
    }
}

void swpy_bind_hooks(nb::module_ &m) {
    // Test hooks: exercise the trampolines (which Steam would call, possibly from another thread).
    m.def("_test_hook", [](int slot, nb::object fn) {
        if (slot == kWarning) { set_handler(kWarning, fn); warning_tramp(2, "warn"); }
        else if (slot == kDebug) { set_handler(kDebug, fn); debug_tramp(k_ESteamNetworkingSocketsDebugOutputType_Msg, "dbg"); }
        else if (slot == kRelay) {
            set_handler(kRelay, fn);
            SteamRelayNetworkStatus_t st{};
            st.m_eAvail = k_ESteamNetworkingAvailability_Current;
            net_tramp<kRelay, SteamRelayNetworkStatus_t>(&st);
        } else throw nb::value_error("unknown slot");
    });

    auto utils = nb::borrow<nb::class_<ISteamUtils>>(nb::type<ISteamUtils>());
    utils.def("SetWarningMessageHook", [](ISteamUtils &self, nb::object pFunction) {
        set_handler(kWarning, pFunction);
        self.SetWarningMessageHook(pFunction.is_none() ? nullptr : &warning_tramp);
    }, nb::arg("pFunction").none(),
       "pFunction(severity: int, message: str) is called from SteamAPI_RunCallbacks(); None removes it.");

    auto input = nb::borrow<nb::class_<ISteamInput>>(nb::type<ISteamInput>());
    input.def("EnableActionEventCallbacks", [](ISteamInput &self, nb::object pCallback) {
        set_handler(kInputEvent, pCallback);
        self.EnableActionEventCallbacks(pCallback.is_none() ? nullptr : &input_event_tramp);
    }, nb::arg("pCallback").none(),
       "pCallback(event: SteamInputActionEvent_t) is called from SteamAPI_RunCallbacks(); None removes it.");

    using U = ISteamNetworkingUtils;
    auto nu = nb::borrow<nb::class_<U>>(nb::type<U>());
    nu.def("SetDebugOutputFunction", [](U &self, ESteamNetworkingSocketsDebugOutputType eDetailLevel, nb::object pfnFunc) {
        set_handler(kDebug, pfnFunc);
        self.SetDebugOutputFunction(eDetailLevel, pfnFunc.is_none() ? nullptr : &debug_tramp);
    }, nb::arg("eDetailLevel"), nb::arg("pfnFunc").none(),
       "pfnFunc(type: ESteamNetworkingSocketsDebugOutputType, message: str) runs from SteamAPI_RunCallbacks(); None removes it.");

    nu.def("SetGlobalCallback_SteamNetConnectionStatusChanged", [](U &self, nb::object fn) {
        set_handler(kConn, fn);
        return self.SetGlobalCallback_SteamNetConnectionStatusChanged(
            fn.is_none() ? nullptr : &net_tramp<kConn, SteamNetConnectionStatusChangedCallback_t>);
    }, nb::arg("fnCallback").none())
      .def("SetGlobalCallback_SteamNetAuthenticationStatusChanged", [](U &self, nb::object fn) {
        set_handler(kAuth, fn);
        return self.SetGlobalCallback_SteamNetAuthenticationStatusChanged(
            fn.is_none() ? nullptr : &net_tramp<kAuth, SteamNetAuthenticationStatus_t>);
    }, nb::arg("fnCallback").none())
      .def("SetGlobalCallback_SteamRelayNetworkStatusChanged", [](U &self, nb::object fn) {
        set_handler(kRelay, fn);
        return self.SetGlobalCallback_SteamRelayNetworkStatusChanged(
            fn.is_none() ? nullptr : &net_tramp<kRelay, SteamRelayNetworkStatus_t>);
    }, nb::arg("fnCallback").none())
      .def("SetGlobalCallback_FakeIPResult", [](U &self, nb::object fn) {
        set_handler(kFakeIP, fn);
        return self.SetGlobalCallback_FakeIPResult(
            fn.is_none() ? nullptr : &net_tramp<kFakeIP, SteamNetworkingFakeIPResult_t>);
    }, nb::arg("fnCallback").none())
      .def("SetGlobalCallback_MessagesSessionRequest", [](U &self, nb::object fn) {
        set_handler(kSessReq, fn);
        return self.SetGlobalCallback_MessagesSessionRequest(
            fn.is_none() ? nullptr : &net_tramp<kSessReq, SteamNetworkingMessagesSessionRequest_t>);
    }, nb::arg("fnCallback").none())
      .def("SetGlobalCallback_MessagesSessionFailed", [](U &self, nb::object fn) {
        set_handler(kSessFail, fn);
        return self.SetGlobalCallback_MessagesSessionFailed(
            fn.is_none() ? nullptr : &net_tramp<kSessFail, SteamNetworkingMessagesSessionFailed_t>);
    }, nb::arg("fnCallback").none());

    // Struct out-params of callback types: returned as (result, struct).
    nu.def("GetRelayNetworkStatus", [](U &self) {
        SteamRelayNetworkStatus_t d{};
        auto r = self.GetRelayNetworkStatus(&d);
        return std::make_tuple(r, out_struct(d));
    });
    auto sockets = nb::borrow<nb::class_<ISteamNetworkingSockets>>(nb::type<ISteamNetworkingSockets>());
    sockets.def("GetAuthenticationStatus", [](ISteamNetworkingSockets &self) {
        SteamNetAuthenticationStatus_t d{};
        auto r = self.GetAuthenticationStatus(&d);
        return std::make_tuple(r, out_struct(d));
    }).def("GetFakeIP", [](ISteamNetworkingSockets &self, int idxFirstPort) {
        SteamNetworkingFakeIPResult_t d{};
        self.GetFakeIP(idxFirstPort, &d);
        return out_struct(d);
    }, nb::arg("idxFirstPort"));

    // Typed config values instead of void* (pointer-typed values are not supported).
    nu.def("SetConfigValue", [](U &self, ESteamNetworkingConfigValue eValue, ESteamNetworkingConfigScope eScopeType,
                                intptr_t scopeObj, ESteamNetworkingConfigDataType eDataType, nb::object pArg) {
        switch (eDataType) {
            case k_ESteamNetworkingConfig_Int32: {
                int32 v = nb::cast<int32>(pArg);
                return self.SetConfigValue(eValue, eScopeType, scopeObj, eDataType, &v);
            }
            case k_ESteamNetworkingConfig_Int64: {
                int64 v = nb::cast<int64>(pArg);
                return self.SetConfigValue(eValue, eScopeType, scopeObj, eDataType, &v);
            }
            case k_ESteamNetworkingConfig_Float: {
                float v = nb::cast<float>(pArg);
                return self.SetConfigValue(eValue, eScopeType, scopeObj, eDataType, &v);
            }
            case k_ESteamNetworkingConfig_String: {
                std::string v = nb::cast<std::string>(pArg);
                return self.SetConfigValue(eValue, eScopeType, scopeObj, eDataType, v.c_str());
            }
            default:
                throw nb::value_error("SetConfigValue supports Int32, Int64, Float and String values");
        }
    }, nb::arg("eValue"), nb::arg("eScopeType"), nb::arg("scopeObj"), nb::arg("eDataType"), nb::arg("pArg"))
      .def("GetConfigValue", [](U &self, ESteamNetworkingConfigValue eValue, ESteamNetworkingConfigScope eScopeType,
                                intptr_t scopeObj) -> nb::object {
        ESteamNetworkingConfigDataType type = k_ESteamNetworkingConfig_Int32;
        std::vector<uint8> buf(4096, 0);
        size_t cb = buf.size();
        auto r = self.GetConfigValue(eValue, eScopeType, scopeObj, &type, buf.data(), &cb);
        nb::object value = nb::none();
        if (r > 0) {
            switch (type) {
                case k_ESteamNetworkingConfig_Int32: value = nb::cast(*(int32 *)buf.data()); break;
                case k_ESteamNetworkingConfig_Int64: value = nb::cast(*(int64 *)buf.data()); break;
                case k_ESteamNetworkingConfig_Float: value = nb::cast(*(float *)buf.data()); break;
                case k_ESteamNetworkingConfig_String:
                    buf.back() = 0;
                    value = nb::cast(std::string((const char *)buf.data()));
                    break;
                default: break;  // pointer values are not exposed
            }
        }
        return nb::make_tuple(r, type, value);
    }, nb::arg("eValue"), nb::arg("eScopeType"), nb::arg("scopeObj"),
       "Returns (ESteamNetworkingGetConfigValueResult, ESteamNetworkingConfigDataType, value).");
}
