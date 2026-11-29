"""Tests that need no running Steam client."""
import struct

import pytest

import steamworks as sw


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
    sw._steamworks._dispatch_raw(101, b"\0")
    assert isinstance(got[0], sw.SteamServersConnected_t)
    cb.Unregister()
    sw._steamworks._dispatch_raw(101, b"\0")
    assert len(got) == 1


def test_callback_fields_and_call_result():
    got = []
    cr = sw.CCallResult(sw.EncryptedAppTicketResponse_t)
    cr.Set(1234, lambda p, io: got.append((p, io)))
    assert cr.IsActive()
    sw._steamworks._dispatch_raw_call_result(1234, 154, struct.pack("i", 1), False)
    p, io = got[0]
    assert p.m_eResult == sw.EResult.k_EResultOK and io is False
    assert not cr.IsActive()


def test_init_without_steam_fails_cleanly():
    ok = sw.SteamAPI_Init()
    assert ok is False
