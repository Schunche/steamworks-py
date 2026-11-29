"""What the generator binds, plus hand-written hints the JSON can't express.

Scaling to the full API means: add the interface name to INTERFACES, rebuild,
read build/.../codegen_report.txt, and add OVERRIDES / renames for anything the
generic rules skipped or got wrong.
"""

# Interfaces whose methods (and accessors, e.g. SteamUser()) get bound.
# Roadmap: 1. ISteamUser  2. ISteamUserStats  3. everything else.
INTERFACES = [
    "ISteamGameServer",
    "ISteamGameServerStats",
    "ISteamNetworkingFakeUDPPort",
    "ISteamUser",
    "ISteamFriends",
    "ISteamUtils",
    "ISteamMatchmaking",
    "ISteamMatchmakingServers",
    "ISteamParties",
    "ISteamRemoteStorage",
    "ISteamUserStats",
    "ISteamApps",
    "ISteamNetworking",
    "ISteamScreenshots",
    "ISteamMusic",
    "ISteamHTTP",
    "ISteamInput",
    "ISteamController",
    "ISteamUGC",
    "ISteamHTMLSurface",
    "ISteamInventory",
    "ISteamTimeline",
    "ISteamVideo",
    "ISteamParentalSettings",
    "ISteamRemotePlay",
    "ISteamNetworkingMessages",
    "ISteamNetworkingSockets",
    "ISteamNetworkingUtils",
]

# Per-method parameter role overrides, keyed "Class::Method" -> {param: role}.
# Roles:
#   in_bytes            void*/uint8* + following size param, treated as input bytes
#   in_array            T* + following count param, passed as a list
#   out_array[:expr]    T* + following count param, returned as list trimmed to C++ expr
#                       (default: the count; `r` is the call's return value)
#   out_bytes           void*/uint8* + following capacity param, returned as bytes
#   out_bytes_ret_len   like out_bytes, but the method's return value is the length written
#   out_string          char* + following capacity param, returned as str
#   out                 scalar/struct pointer returned to the caller
#   in                  pass the parameter through as-is
OVERRIDES: dict[str, dict[str, str]] = {
    # Not const in the header, but it is an input buffer.
    "ISteamUser::RequestEncryptedAppTicket": {"pDataToInclude": "in_bytes"},
    "ISteamUserStats::GetGlobalStatHistory": {"pData": "out_array:r"},
    "ISteamUserStats::GetDownloadedLeaderboardEntry": {"pDetails": "out_array:pLeaderboardEntry.m_cDetails"},
    "ISteamUGC::CreateQueryUGCDetailsRequest": {"pvecPublishedFileID": "in_array"},
    "ISteamUGC::StartPlaytimeTracking": {"pvecPublishedFileID": "in_array"},
    "ISteamUGC::StopPlaytimeTracking": {"pvecPublishedFileID": "in_array"},
    "ISteamUGC::SetItemsDisabledLocally": {"pvecPublishedFileIDs": "in_array"},
    "ISteamUGC::SetSubscriptionsLoadOrder": {"pvecPublishedFileIDs": "in_array"},
    "ISteamApps::GetInstalledDepots": {"pvecDepots": "out_array:r"},
    "ISteamUser::InitiateGameConnection_DEPRECATED": {"pAuthBlob": "out_bytes_ret_len"},
}

# Anything here is skipped entirely (reported, not bound).
EXCLUDE_METHODS: set[str] = {
    # In the JSON but not declared in the headers.
    "MatchMakingKeyValuePair_t::Construct", "gameserveritem_t::Construct", "servernetadr_t::Construct",
}
# Declared in the JSON but not usable from the public headers (opaque or private).
EXCLUDE_STRUCTS: set[str] = {
    "SteamDatagramHostedAddress", "SteamDatagramGameCoordinatorServerLogin",
    "SteamNetworkingMessage_t",  # hand-written in src/cpp/extras.cpp (owned, must be Release()d)
}
# "Struct.field" or "Struct.*": fields that are private or inside a union in the headers.
EXCLUDE_FIELDS: set[str] = {
    "servernetadr_t.*", "gameserveritem_t.m_szServerName",
    "SteamNetworkingConfigValue_t.m_int64",
}
EXCLUDE_CALLBACKS: set[str] = set()
EXCLUDE_ENUMS: set[str] = set()
EXCLUDE_CONSTS: set[str] = {
    # Declared only in headers that are not part of the public SDK.
    "k_cbSteamDatagramMaxSerializedTicket", "k_cbMaxSteamDatagramGameCoordinatorServerLoginAppData",
    "k_cbMaxSteamDatagramGameCoordinatorServerLoginSerialized",
    "k_cbSteamNetworkingSocketsFakeUDPPortRecommendedMTU", "k_cbSteamNetworkingSocketsFakeUDPPortMaxMessageSize",
}

# Bound by hand in src/cpp/extras.cpp or hooks.cpp. The generator skips these without counting
# them as unbound; keep this list in sync when adding wrappers.
HAND_WRITTEN: set[str] = {
    "ISteamMatchmakingServers::RequestInternetServerList",
    "ISteamMatchmakingServers::RequestLANServerList",
    "ISteamMatchmakingServers::RequestFriendsServerList",
    "ISteamMatchmakingServers::RequestFavoritesServerList",
    "ISteamMatchmakingServers::RequestHistoryServerList",
    "ISteamMatchmakingServers::RequestSpectatorServerList",
    "ISteamMatchmakingServers::ReleaseRequest",
    "ISteamMatchmakingServers::GetServerDetails",
    "ISteamMatchmakingServers::CancelQuery",
    "ISteamMatchmakingServers::RefreshQuery",
    "ISteamMatchmakingServers::IsRefreshing",
    "ISteamMatchmakingServers::GetServerCount",
    "ISteamMatchmakingServers::RefreshServer",
    "ISteamMatchmakingServers::PingServer",
    "ISteamMatchmakingServers::PlayerDetails",
    "ISteamMatchmakingServers::ServerRules",
    "ISteamMatchmakingServers::ServerFriends",
    "ISteamMatchmakingServers::CancelServerQuery",

    "ISteamNetworkingFakeUDPPort::ReceiveMessages",
    "ISteamInventory::GetResultItemProperty", "ISteamInventory::GetItemDefinitionProperty",
    "ISteamInventory::GetItemDefinitionIDs", "ISteamInventory::GetEligiblePromoItemDefinitionIDs",
    "ISteamInventory::GetResultItems", "ISteamInventory::SerializeResult", "ISteamInventory::GetItemsWithPrices",
    "ISteamVideo::GetOPFStringForApp", "ISteamUGC::GetSupportedGameVersionData",
    "ISteamParties::GetAvailableBeaconLocations", "ISteamRemotePlay::GetInput",
    "ISteamNetworkingSockets::GetConnectionRealTimeStatus", "ISteamNetworkingSockets::GetCertificateRequest",
    "ISteamNetworkingSockets::SetCertificate", "ISteamNetworkingSockets::CreateFakeUDPPort",
    "ISteamNetworkingMessages::ReceiveMessagesOnChannel",
    "ISteamNetworkingSockets::ReceiveMessagesOnConnection", "ISteamNetworkingSockets::ReceiveMessagesOnPollGroup",
    "ISteamNetworkingSockets::SendMessages", "ISteamNetworkingUtils::AllocateMessage",
    "ISteamHTMLSurface::MouseUp", "ISteamHTMLSurface::MouseDown", "ISteamHTMLSurface::MouseDoubleClick",
    "ISteamHTMLSurface::KeyDown", "ISteamHTMLSurface::KeyUp", "ISteamHTMLSurface::KeyChar",
    "ISteamHTMLSurface::FileLoadDialogResponse",
    "ISteamUtils::SetWarningMessageHook", "ISteamInput::EnableActionEventCallbacks",
    "ISteamNetworkingUtils::SetDebugOutputFunction",
    "ISteamNetworkingUtils::SetGlobalCallback_SteamNetConnectionStatusChanged",
    "ISteamNetworkingUtils::SetGlobalCallback_SteamNetAuthenticationStatusChanged",
    "ISteamNetworkingUtils::SetGlobalCallback_SteamRelayNetworkStatusChanged",
    "ISteamNetworkingUtils::SetGlobalCallback_FakeIPResult",
    "ISteamNetworkingUtils::SetGlobalCallback_MessagesSessionRequest",
    "ISteamNetworkingUtils::SetGlobalCallback_MessagesSessionFailed",
    "ISteamNetworkingUtils::GetRelayNetworkStatus", "ISteamNetworkingSockets::GetAuthenticationStatus",
    "ISteamNetworkingSockets::GetFakeIP",
    "ISteamNetworkingUtils::SetConfigValue", "ISteamNetworkingUtils::GetConfigValue",
}

# Intentionally not bound, with the reason. The public SDK only forward-declares or omits these types,
# or the method takes a raw pointer that has no safe Python form.
# Methods whose parameter type is missing from the public SDK. If the user's SDK does define the type
# (full definition, not a forward declaration), the method is bound automatically.
UNSUPPORTED_NEEDS: dict[str, str] = {
    "ISteamNetworkingSockets::ReceivedRelayAuthTicket": "SteamDatagramRelayAuthTicket",
    "ISteamNetworkingSockets::FindRelayAuthTicketForServer": "SteamDatagramRelayAuthTicket",
    "ISteamNetworkingSockets::GetHostedDedicatedServerAddress": "SteamDatagramHostedAddress",
    "ISteamNetworkingSockets::GetGameCoordinatorServerLogin": "SteamDatagramGameCoordinatorServerLogin",
    "ISteamNetworkingSockets::ConnectP2PCustomSignaling": "ISteamNetworkingConnectionSignaling",
    "ISteamNetworkingSockets::ReceivedP2PCustomSignal": "ISteamNetworkingSignalingRecvContext",
}

UNSUPPORTED: dict[str, str] = {
    "ISteamNetworkingSockets::ReceivedRelayAuthTicket": "SteamDatagramRelayAuthTicket is not in the public SDK",
    "ISteamNetworkingSockets::FindRelayAuthTicketForServer": "SteamDatagramRelayAuthTicket is not in the public SDK",
    "ISteamNetworkingSockets::GetHostedDedicatedServerAddress": "SteamDatagramHostedAddress is not in the public SDK",
    "ISteamNetworkingSockets::GetGameCoordinatorServerLogin": "SteamDatagramGameCoordinatorServerLogin is not in the public SDK",
    "ISteamNetworkingSockets::ConnectP2PCustomSignaling": "ISteamNetworkingConnectionSignaling is only forward-declared in the public SDK",
    "ISteamNetworkingSockets::ReceivedP2PCustomSignal": "ISteamNetworkingSignalingRecvContext is only forward-declared in the public SDK",
    "ISteamNetworkingUtils::SetGlobalConfigValuePtr": "raw pointer config values have no safe Python form (use the SetGlobalCallback_* methods)",
    "ISteamInput::SetDualSenseTriggerEffect": "ScePadTriggerEffectParam is a PlayStation-style struct that is not described in steam_api.json",
}
