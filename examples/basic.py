"""Minimal steamworks-py example using Spacewar (app ID 480).

Start Steam and log in, then run:  python examples/basic.py
"""

import sys
import time
from pathlib import Path

import steamworks as sw

APP_ID = 480
ACHIEVEMENT = "ACH_WIN_ONE_GAME"  # one of Spacewar's achievements
RUN_SECONDS = 5


def on_user_stats(param: sw.UserStatsReceived_t, bIOFailure: bool) -> None:
    if bIOFailure or param.m_eResult != sw.EResult.k_EResultOK:
        print("Could not receive user stats:", "IO failure" if bIOFailure else param.m_eResult)
        return
    stats = sw.SteamUserStats()
    # For the local user, RequestUserStats results are read with GetUserAchievement.
    ok, achieved = stats.GetUserAchievement(param.m_steamIDUser, ACHIEVEMENT)
    if not ok:
        print(f"Achievement {ACHIEVEMENT} not found")
        return
    name = stats.GetAchievementDisplayAttribute(ACHIEVEMENT, "name")
    print(f"Achievement {ACHIEVEMENT} ({name}): {'unlocked' if achieved else 'locked'}")


def main() -> int:
    # Steam reads the app ID from this file when the game isn't launched by Steam.
    appid_file = Path("steam_appid.txt")
    if not appid_file.exists():
        appid_file.write_text(f"{APP_ID}\n")

    result, error = sw.SteamAPI_InitEx()
    if result != sw.ESteamAPIInitResult.k_ESteamAPIInitResult_OK:
        print(f"SteamAPI_InitEx failed: {error}", file=sys.stderr)
        if not sw.SteamAPI_IsSteamRunning():
            print("Steam is not running. Start Steam, log in, and try again.", file=sys.stderr)
        return 1

    try:
        user = sw.SteamUser()
        friends = sw.SteamFriends()
        apps = sw.SteamApps()
        utils = sw.SteamUtils()

        steam_id = user.GetSteamID()
        print("Persona name:", friends.GetPersonaName())
        print("SteamID:", steam_id)
        print("Friends:", friends.GetFriendCount(sw.EFriendFlags.k_EFriendFlagImmediate))
        print("App ID:", utils.GetAppID())
        print("Subscribed:", apps.BIsSubscribed())
        print("Game language:", apps.GetCurrentGameLanguage())
        print("Available languages:", apps.GetAvailableGameLanguages())
        print("Steam UI language:", utils.GetSteamUILanguage())

        # SDK 1.65 has no RequestCurrentStats(): the client syncs the local user's
        # stats before launch. RequestUserStats shows the call result round trip.
        call = sw.SteamUserStats().RequestUserStats(steam_id)
        stats_result = sw.CCallResult(sw.UserStatsReceived_t)
        stats_result.Set(call, on_user_stats)

        end = time.monotonic() + RUN_SECONDS
        while time.monotonic() < end:
            sw.SteamAPI_RunCallbacks()
            time.sleep(0.05)

        if stats_result.IsActive():
            print("Timed out waiting for user stats")
    finally:
        sw.SteamAPI_Shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
