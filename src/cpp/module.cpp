// Hand-written core: SteamAPI_* lifecycle, CSteamID / CGameID, callback dispatch.
// Everything interface-specific is generated (see codegen/).
#include "common.h"

namespace {

swpy::ConverterMap g_converters;
swpy::ConverterMap g_converters_gs;  // game server domain overrides (reused ids)
nb::object g_on_callback;     // f(callback_struct)
nb::object g_on_call_result;  // f(hAPICall, callback_struct_or_None, bIOFailure)
bool g_manual_dispatch = false;

}  // namespace

nb::object swpy_convert(int id, const void *data, size_t size) {
    auto it = g_converters.find(id);
    if (it == g_converters.end() || size < it->second.size) return nb::none();
    return it->second.fn(data);
}

namespace {
nb::object convert(int id, const void *data, size_t size) { return swpy_convert(id, data, size); }

void enable_manual_dispatch() {
    if (!g_manual_dispatch) {
        SteamAPI_ManualDispatch_Init();
        g_manual_dispatch = true;
    }
}

nb::object convert_gs(int id, const void *data, size_t size) {
    auto it = g_converters_gs.find(id);
    if (it != g_converters_gs.end() && size >= it->second.size) return it->second.fn(data);
    return convert(id, data, size);
}

// Same loop as the example in steam_api.h, delivering to Python. gameserver: the game server pipe
// (a few callback ids are reused between the user and game server domains).
void pump(HSteamPipe pipe, bool gameserver) {
    if (!pipe) return;
    auto conv = [gameserver](int id, const void *d, size_t n) { return gameserver ? convert_gs(id, d, n) : convert(id, d, n); };
    SteamAPI_ManualDispatch_RunFrame(pipe);
    CallbackMsg_t msg;
    while (SteamAPI_ManualDispatch_GetNextCallback(pipe, &msg)) {
        struct Free {
            HSteamPipe p;
            ~Free() { SteamAPI_ManualDispatch_FreeLastCallback(p); }
        } free_last{pipe};

        if (msg.m_iCallback == SteamAPICallCompleted_t::k_iCallback) {
            auto *done = reinterpret_cast<const SteamAPICallCompleted_t *>(msg.m_pubParam);
            std::vector<uint8> buf(std::max<uint32>(done->m_cubParam, 1));
            bool failed = false;
            nb::object obj = nb::none();
            if (SteamAPI_ManualDispatch_GetAPICallResult(pipe, done->m_hAsyncCall, buf.data(),
                                                         (int)done->m_cubParam, done->m_iCallback,
                                                         &failed)) {
                obj = conv(done->m_iCallback, buf.data(), done->m_cubParam);
            } else {
                failed = true;
            }
            if (g_on_call_result.is_valid())
                g_on_call_result((uint64)done->m_hAsyncCall, obj, failed);
        }
        nb::object obj = conv(msg.m_iCallback, msg.m_pubParam, (size_t)msg.m_cubParam);
        if (!obj.is_none() && g_on_callback.is_valid()) g_on_callback(obj);
    }
    swpy_drain_posted();  // hooks and matchmaking responses queued while Steam ran
}

void run_callbacks() {
    swpy_drain_posted();
    if (g_manual_dispatch) pump(SteamAPI_GetHSteamPipe(), false);
}

void run_gameserver_callbacks() {
    swpy_drain_posted();
    if (g_manual_dispatch) pump(SteamGameServer_GetHSteamPipe(), true);
}

void bind_steamid(nb::module_ &m) {
    nb::class_<CSteamID>(m, "CSteamID")
        .def(nb::init<>())
        .def(nb::init<uint64>(), nb::arg("ulSteamID"))
        .def(nb::init<uint32, EUniverse, EAccountType>(), nb::arg("unAccountID"),
             nb::arg("eUniverse"), nb::arg("eAccountType"))
        .def("Set", &CSteamID::Set, nb::arg("unAccountID"), nb::arg("eUniverse"),
             nb::arg("eAccountType"))
        .def("SetFromUint64", &CSteamID::SetFromUint64, nb::arg("ulSteamID"))
        .def("ConvertToUint64", &CSteamID::ConvertToUint64)
        .def("GetStaticAccountKey", &CSteamID::GetStaticAccountKey)
        .def("BBlankAnonAccount", &CSteamID::BBlankAnonAccount)
        .def("BGameServerAccount", &CSteamID::BGameServerAccount)
        .def("BPersistentGameServerAccount", &CSteamID::BPersistentGameServerAccount)
        .def("BAnonGameServerAccount", &CSteamID::BAnonGameServerAccount)
        .def("BContentServerAccount", &CSteamID::BContentServerAccount)
        .def("BClanAccount", &CSteamID::BClanAccount)
        .def("BChatAccount", &CSteamID::BChatAccount)
        .def("IsLobby", &CSteamID::IsLobby)
        .def("BIndividualAccount", &CSteamID::BIndividualAccount)
        .def("BAnonAccount", &CSteamID::BAnonAccount)
        .def("BAnonUserAccount", &CSteamID::BAnonUserAccount)
        .def("BConsoleUserAccount", &CSteamID::BConsoleUserAccount)
        .def("SetAccountID", &CSteamID::SetAccountID, nb::arg("unAccountID"))
        .def("SetAccountInstance", &CSteamID::SetAccountInstance, nb::arg("unInstance"))
        .def("GetAccountID", &CSteamID::GetAccountID)
        .def("GetUnAccountInstance", &CSteamID::GetUnAccountInstance)
        .def("GetEAccountType", &CSteamID::GetEAccountType)
        .def("GetEUniverse", &CSteamID::GetEUniverse)
        .def("SetEUniverse", &CSteamID::SetEUniverse, nb::arg("eUniverse"))
        .def("IsValid", &CSteamID::IsValid)
        .def("__int__", &CSteamID::ConvertToUint64)
        .def("__index__", &CSteamID::ConvertToUint64)
        .def("__hash__", [](const CSteamID &s) { return std::hash<uint64>{}(s.ConvertToUint64()); })
        .def("__eq__", [](const CSteamID &a, const CSteamID &b) { return a == b; })
        .def("__ne__", [](const CSteamID &a, const CSteamID &b) { return a != b; })
        .def("__lt__", [](const CSteamID &a, const CSteamID &b) { return a < b; })
        .def("__repr__", [](const CSteamID &s) {
            return "CSteamID(" + std::to_string(s.ConvertToUint64()) + ")";
        })
        .def("__str__", [](const CSteamID &s) { return std::to_string(s.ConvertToUint64()); });
    nb::implicitly_convertible<uint64, CSteamID>();

    nb::class_<CGameID>(m, "CGameID")
        .def(nb::init<>())
        .def(nb::init<uint64>(), nb::arg("ulGameID"))
        .def("ToUint64", &CGameID::ToUint64)
        .def("IsSteamApp", &CGameID::IsSteamApp)
        .def("IsMod", &CGameID::IsMod)
        .def("IsShortcut", &CGameID::IsShortcut)
        .def("AppID", &CGameID::AppID)
        .def("ModID", &CGameID::ModID)
        .def("IsValid", &CGameID::IsValid)
        .def("Reset", &CGameID::Reset)
        .def("__int__", &CGameID::ToUint64)
        .def("__index__", &CGameID::ToUint64)
        .def("__hash__", [](const CGameID &g) { return std::hash<uint64>{}(g.ToUint64()); })
        .def("__eq__", [](const CGameID &a, const CGameID &b) { return a == b; })
        .def("__repr__", [](const CGameID &g) {
            return "CGameID(" + std::to_string(g.ToUint64()) + ")";
        });
    nb::implicitly_convertible<uint64, CGameID>();
}

void bind_core(nb::module_ &m) {
    m.def("SteamAPI_Init", []() {
        bool ok = SteamAPI_Init();
        if (ok) enable_manual_dispatch();
        return ok;
    }, "Initialize the Steam API. Returns True on success. Prefer SteamAPI_InitEx() for an error message.");

    m.def("SteamAPI_InitEx", []() {
        SteamErrMsg err{};
        ESteamAPIInitResult r = SteamAPI_InitEx(&err);
        if (r == k_ESteamAPIInitResult_OK) enable_manual_dispatch();
        return std::make_tuple(r, swpy::to_str(err, sizeof(err)));
    }, "Initialize the Steam API. Returns (ESteamAPIInitResult, error message).");

    m.def("SteamGameServer_InitEx", [](uint32 unIP, uint16 usGamePort, uint16 usQueryPort, EServerMode eServerMode,
                                       const char *pchVersionString) {
        SteamErrMsg err{};
        ESteamAPIInitResult r = SteamGameServer_InitEx(unIP, usGamePort, usQueryPort, eServerMode, pchVersionString, &err);
        if (r == k_ESteamAPIInitResult_OK) enable_manual_dispatch();
        return std::make_tuple(r, swpy::to_str(err, sizeof(err)));
    }, nb::arg("unIP"), nb::arg("usGamePort"), nb::arg("usQueryPort"), nb::arg("eServerMode"),
       nb::arg("pchVersionString"), "Returns (ESteamAPIInitResult, error message).");
    m.def("SteamGameServer_Init", [](uint32 unIP, uint16 usGamePort, uint16 usQueryPort, EServerMode eServerMode,
                                     const char *pchVersionString) {
        bool ok = SteamGameServer_Init(unIP, usGamePort, usQueryPort, eServerMode, pchVersionString);
        if (ok) enable_manual_dispatch();
        return ok;
    }, nb::arg("unIP"), nb::arg("usGamePort"), nb::arg("usQueryPort"), nb::arg("eServerMode"),
       nb::arg("pchVersionString"));
    m.def("SteamGameServer_Shutdown", &SteamGameServer_Shutdown);
    m.def("SteamGameServer_RunCallbacks", &run_gameserver_callbacks,
          "Dispatch game server callbacks and call results to registered Python handlers.");
    m.def("SteamGameServer_BSecure", &SteamGameServer_BSecure);
    m.def("SteamGameServer_GetSteamID", []() { return CSteamID(SteamGameServer_GetSteamID()); });
    m.def("SteamGameServer_GetHSteamPipe", &SteamGameServer_GetHSteamPipe);
    m.def("SteamGameServer_GetHSteamUser", &SteamGameServer_GetHSteamUser);

    m.def("SteamAPI_Shutdown", []() {
        SteamAPI_Shutdown();
        g_manual_dispatch = false;
    });
    m.def("SteamAPI_RunCallbacks", &run_callbacks,
          "Dispatch pending callbacks and call results to registered Python handlers. "
          "Call this regularly (e.g. once per frame).");
    m.def("SteamAPI_RestartAppIfNecessary", &SteamAPI_RestartAppIfNecessary, nb::arg("unOwnAppID"));
    m.def("SteamAPI_ReleaseCurrentThreadMemory", &SteamAPI_ReleaseCurrentThreadMemory);
    m.def("SteamAPI_IsSteamRunning", &SteamAPI_IsSteamRunning);
    m.def("SteamAPI_GetSteamInstallPath", []() { return swpy::opt_str(SteamAPI_GetSteamInstallPath()); });
    m.def("SteamAPI_GetHSteamPipe", &SteamAPI_GetHSteamPipe);
    m.def("SteamAPI_GetHSteamUser", &SteamAPI_GetHSteamUser);

    m.def("_type_kind", [](nb::handle t) { return swpy::type_kind(t); });  // test hook
    m.def("_set_dispatchers", [](nb::object on_callback, nb::object on_call_result) {
        g_on_callback = std::move(on_callback);
        g_on_call_result = std::move(on_call_result);
    });
    m.def("_clear_dispatchers", []() {
        g_on_callback = nb::object();
        g_on_call_result = nb::object();
        swpy_clear_hooks();
    });
    // Test hook: deliver a raw callback struct through the normal conversion path.
    m.def("_dispatch_raw", [](int id, nb::bytes data) {
        nb::object obj = convert(id, data.c_str(), data.size());
        if (!obj.is_none() && g_on_callback.is_valid()) g_on_callback(obj);
        return obj;
    });
    m.def("_dispatch_raw_call_result", [](uint64 call, int id, nb::bytes data, bool failed) {
        nb::object obj = convert(id, data.c_str(), data.size());
        if (g_on_call_result.is_valid()) g_on_call_result(call, obj, failed);
    });
}

}  // namespace

NB_MODULE(_steamworks, m) {
    m.attr("STEAMWORKS_SDK_VERSION") = STEAMWORKS_SDK_VERSION_STR;
    swpy_bind_enums(m);
    swpy_bind_consts(m);
    bind_steamid(m);
    swpy_bind_structs(m);
    swpy_bind_callbacks(m);
    swpy_bind_interfaces(m);
    swpy_bind_extras(m);
    swpy_bind_hooks(m);
    swpy_bind_matchmaking(m);
    bind_core(m);
    swpy_register_converters(g_converters, g_converters_gs);
}
