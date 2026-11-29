"""What the generator binds, plus hand-written hints the JSON can't express.

Scaling to the full API means: add the interface name to INTERFACES, rebuild,
read build/.../codegen_report.txt, and add OVERRIDES / renames for anything the
generic rules skipped or got wrong.
"""

# Interfaces whose methods (and accessors, e.g. SteamUser()) get bound.
# Roadmap: 1. ISteamUser  2. ISteamUserStats  3. everything else.
INTERFACES = [
    "ISteamUser",
    "ISteamUserStats",
    "ISteamFriends",
    "ISteamUtils",
    "ISteamApps",
]

# Per-method parameter role overrides, keyed "Class::Method" -> {param: role}.
# Roles:
#   in_bytes            void*/uint8* + following size param, treated as input bytes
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
    "ISteamApps::GetInstalledDepots": {"pvecDepots": "out_array:r"},
    "ISteamUser::InitiateGameConnection_DEPRECATED": {"pAuthBlob": "out_bytes_ret_len"},
}

# Anything here is skipped entirely (reported, not bound).
EXCLUDE_METHODS: set[str] = {
    # In the JSON but not declared in the headers.
    "MatchMakingKeyValuePair_t::Construct", "gameserveritem_t::Construct", "servernetadr_t::Construct",
}
# Declared in the JSON but not usable from the public headers (opaque or private).
EXCLUDE_STRUCTS: set[str] = {"SteamDatagramHostedAddress", "SteamDatagramGameCoordinatorServerLogin"}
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
