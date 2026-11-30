"""Tests that need no running Steam client."""
import struct

import pytest

import steamworks as sw
from typing import Any

# Private test hooks are not in the generated stubs.
core: Any = sw._steamworks  # pyright: ignore[reportPrivateUsage]


def doc(obj: Any) -> str:
    return obj.__doc__ or ""


def test_version_and_ids():
    assert sw.STEAMWORKS_SDK_VERSION
    s = sw.CSteamID(76561197960287930)
    assert s.GetAccountID() == 22202
    assert s.BIndividualAccount() and s.IsValid()
    assert s == sw.CSteamID(76561197960287930) and int(s) == 76561197960287930
    assert sw.CGameID(480).AppID() == 480


def test_enums_consts():
    assert sw.k_EResultOK == sw.EResult.k_EResultOK == 1
    assert sw.k_uAppIdInvalid == 0


def test_interface_before_init():
    assert sw.SteamUser() is None
    assert sw.SteamAPI_RunCallbacks() is None  # safe before init


def test_interface_methods_exist():
    for name in ("BLoggedOn", "GetSteamID", "GetAuthSessionTicket", "GetVoice",
                 "RequestEncryptedAppTicket", "GetEncryptedAppTicket", "GetUserDataFolder"):
        assert hasattr(sw.ISteamUser, name)


def test_callback_dispatch():
    got = []
    cb = sw.CCallback(sw.SteamServersConnected_t, got.append)
    assert cb.IsRegistered()
    core._dispatch_raw(101, b"\0")
    assert isinstance(got[0], sw.SteamServersConnected_t)
    cb.Unregister()
    core._dispatch_raw(101, b"\0")
    assert len(got) == 1


def test_callback_fields_and_call_result():
    got = []
    cr = sw.CCallResult(sw.EncryptedAppTicketResponse_t)
    cr.Set(1234, lambda p, io: got.append((p, io)))
    assert cr.IsActive()
    core._dispatch_raw_call_result(1234, 154, struct.pack("i", 1), False)
    p, io = got[0]
    assert p.m_eResult == sw.EResult.k_EResultOK and io is False
    assert not cr.IsActive()


@pytest.mark.skipif(sw.SteamAPI_IsSteamRunning(), reason="Steam is running: init would succeed and stay active")
def test_init_without_steam_fails_cleanly():
    ok = sw.SteamAPI_Init()
    assert ok is False


def test_userstats_methods_and_merged_overloads():
    for name in ("GetStat", "SetStat", "GetUserStat", "GetGlobalStat", "GetAchievement",
                 "SetAchievement", "StoreStats", "RequestUserStats", "FindLeaderboard",
                 "GetAchievementProgressLimits", "UploadLeaderboardScore"):
        assert hasattr(sw.ISteamUserStats, name)
    assert sw.SteamUserStats() is None
    assert "type" in doc(sw.ISteamUserStats.GetStat)


def test_userstats_callbacks():
    got = []
    cb = sw.CCallback(sw.UserStatsReceived_t, got.append)
    # m_nGameID(u64), m_eResult(int), m_steamIDUser(u64)
    raw = struct.pack("<QiQ", 480, 1, 76561197960287930)
    core._dispatch_raw(sw.UserStatsReceived_t.k_iCallback, raw)
    assert got[0].m_nGameID == 480 and got[0].m_eResult == sw.EResult.k_EResultOK
    assert int(got[0].m_steamIDUser) == 76561197960287930
    cb.Unregister()


def test_more_interfaces():
    for cls, names in {
        sw.ISteamFriends: ("GetPersonaName", "GetFriendCount", "GetFriendByIndex", "GetFriendsGroupMembersList",
                           "GetFriendGamePlayed", "ActivateGameOverlay"),
        sw.ISteamUtils: ("GetAppID", "GetImageSize", "GetImageRGBA", "IsOverlayEnabled"),
        sw.ISteamApps: ("BIsSubscribed", "GetAppInstallDir", "GetInstalledDepots", "GetCurrentGameLanguage"),
    }.items():
        for n in names:
            assert hasattr(cls, n), (cls, n)
    assert sw.SteamFriends() is None and sw.SteamUtils() is None and sw.SteamApps() is None


def test_out_array_methods_are_bounded():
    # array out-params must be returned as lists (no single-element buffer overflow)
    assert "list[" in doc(sw.ISteamFriends.GetFriendsGroupMembersList)
    assert "list[" in doc(sw.ISteamApps.GetInstalledDepots)
    assert "list[" in doc(sw.ISteamUserStats.GetDownloadedLeaderboardEntry)


def test_all_interfaces_and_accessors():
    for acc in ("SteamUGC", "SteamRemoteStorage", "SteamInput", "SteamInventory", "SteamNetworkingSockets",
                "SteamNetworkingMessages", "SteamHTTP", "SteamMatchmaking", "SteamScreenshots", "SteamTimeline"):
        assert getattr(sw, acc)() is None, acc
    assert sw.SteamGameServerUtils() is None
    for cls in (sw.ISteamUGC, sw.ISteamInput, sw.ISteamInventory, sw.ISteamNetworkingSockets):
        assert cls.__name__.startswith("ISteam")


def test_unsafe_pointer_methods_use_lists():
    # input/output arrays are lists, never a single element behind a pointer
    assert "list[" in doc(sw.ISteamInput.GetConnectedControllers)
    assert "Sequence[int]" in doc(sw.ISteamUGC.StartPlaytimeTracking)
    assert "Sequence[int]" in doc(sw.ISteamUGC.CreateQueryUGCDetailsRequest)
    assert "Sequence[int]" in doc(sw.ISteamUserStats.UploadLeaderboardScore)
    # hand-written two-call wrappers
    assert hasattr(sw.ISteamVideo, "GetOPFStringForApp")
    assert hasattr(sw.ISteamInventory, "GetResultItems")

def test_type_selector_accepts_ctypes():
    import ctypes
    us = sw.ISteamUserStats
    assert "type" in doc(us.GetStat)
    # Without Steam there is no interface instance, so check the C++ selector directly.
    kinds = core._type_kind
    assert [kinds(t) for t in (int, float, ctypes.c_int32, ctypes.c_int64, ctypes.c_uint32,
                               ctypes.c_float, ctypes.c_double, str)] == [0, 1, 0, 0, 0, 1, 1, -1]


def test_handwritten_wrappers():
    assert hasattr(sw, "SteamNetworkingMessage_t")
    for n in ("GetData", "SetData", "Release", "m_conn", "m_cbSize"):
        assert hasattr(sw.SteamNetworkingMessage_t, n), n
    assert "SteamNetworkingMessage_t" in doc(sw.ISteamNetworkingSockets.ReceiveMessagesOnConnection)
    assert "bDeleteFailedMessages" in doc(sw.ISteamNetworkingSockets.SendMessages)
    assert hasattr(sw.ISteamNetworkingUtils, "AllocateMessage")
    assert sw.ISteamHTMLSurface.eHTMLMouseButton_Right == 1
    assert sw.ISteamHTMLSurface.k_eHTMLKeyModifier_ShiftDown == 4
    assert "Sequence[steamworks._steamworks.SteamNetworkingConfigValue_t]" in doc(sw.ISteamNetworkingSockets.CreateListenSocketIP)
    assert hasattr(sw.ISteamNetworkingSockets, "ConfigureConnectionLanes")


def test_hooks_are_delivered_from_run_callbacks():
    got: list[Any] = []
    core._test_hook(0, lambda *a: got.append(("warn", a)))
    core._test_hook(2, lambda *a: got.append(("dbg", a)))
    core._test_hook(5, lambda st: got.append(("relay", st)))
    assert got == []  # queued, not run on the posting thread
    sw.SteamAPI_RunCallbacks()
    kinds = [g[0] for g in got]
    assert kinds == ["warn", "dbg", "relay"]
    assert got[0][1] == (2, "warn")
    assert got[2][1].m_eAvail == sw.ESteamNetworkingAvailability.k_ESteamNetworkingAvailability_Current
    assert hasattr(sw.ISteamUtils, "SetWarningMessageHook")
    assert hasattr(sw.ISteamNetworkingUtils, "SetGlobalCallback_FakeIPResult")


def test_two_call_and_string_array_wrappers():
    for cls, names in {
        sw.ISteamInventory: ("GetResultItems", "GetResultItemProperty", "SerializeResult", "GetItemDefinitionIDs"),
        sw.ISteamUGC: ("SetItemTags", "AddRequiredTagGroup", "GetSupportedGameVersionData"),
        sw.ISteamRemoteStorage: ("PublishWorkshopFile", "GetUGCDetails"),
        sw.ISteamNetworkingSockets: ("GetCertificateRequest", "CreateFakeUDPPort", "GetConnectionRealTimeStatus"),
        sw.ISteamNetworkingFakeUDPPort: ("ReceiveMessages", "SendMessageToFakeIP", "DestroyFakeUDPPort"),
    }.items():
        for n in names:
            assert hasattr(cls, n), (cls, n)
    assert "list[str]" in doc(sw.ISteamUGC.SetItemTags) or "Sequence[str]" in doc(sw.ISteamUGC.SetItemTags)


def test_matchmaking_shim_surface():
    for n in ("RequestInternetServerList", "RequestLANServerList", "PingServer", "PlayerDetails", "ServerRules",
              "ServerFriends", "GetServerDetails", "ReleaseRequest", "CancelServerQuery"):
        assert hasattr(sw.ISteamMatchmakingServers, n), n

    class Listener(sw.ISteamMatchmakingServerListResponse):
        pass

    Listener().RefreshComplete(1, 0)  # base class methods are no-ops
    assert sw.SteamMatchmakingServers() is None


def test_game_server_api():
    for n in ("SteamGameServer_InitEx", "SteamGameServer_Shutdown", "SteamGameServer_RunCallbacks",
              "SteamGameServer_BSecure", "SteamGameServer_GetSteamID"):
        assert hasattr(sw, n), n
    assert sw.SteamGameServer() is None and sw.SteamGameServerStats() is None
    assert hasattr(sw.ISteamGameServer, "LogOnAnonymous") and hasattr(sw.ISteamGameServerStats, "RequestUserStats")
    # ids shared between the user and game server domains stay distinct classes
    assert sw.GSStatsUnloaded_t is not sw.UserStatsUnloaded_t
    assert sw.GSStatsUnloaded_t.k_iCallback == sw.UserStatsUnloaded_t.k_iCallback
    sw.SteamGameServer_RunCallbacks()  # safe before init


def test_docstrings_come_from_sdk_headers():
    assert "Steam" in doc(sw.ISteamUser.BLoggedOn)
    assert doc(sw.SteamServersConnected_t).strip()
    assert doc(sw.EResult).strip()
