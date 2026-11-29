"""How a shipped game makes sure it runs through Steam.

Call SteamAPI_RestartAppIfNecessary() before SteamAPI_Init(). If it returns True,
the game was not started by Steam: Steam is being asked to start it (opening the
client if needed), so this process must exit right away.

* It does nothing (returns False) while a steam_appid.txt file is in the working
  directory. That file is for development; don't ship it. basic.py writes one, so
  delete it to see the restart happen.
* It only works for apps the logged-in account owns. Steam launches the app that is
  installed for that app ID, not this script. With 480, that means Spacewar.
"""

import sys

import steamworks as sw

APP_ID = 480  # replace with your own app ID


def main() -> int:
    if sw.SteamAPI_RestartAppIfNecessary(APP_ID):
        print("Not started through Steam. Asking Steam to launch the app; exiting.")
        return 0

    result, error = sw.SteamAPI_InitEx()
    if result != sw.ESteamAPIInitResult.k_ESteamAPIInitResult_OK:
        print(f"SteamAPI_InitEx failed: {error}", file=sys.stderr)
        return 1

    try:
        print("Running as app", sw.SteamUtils().GetAppID())
        print("Hello,", sw.SteamFriends().GetPersonaName())
        # A real game calls this once per frame in its main loop.
        sw.SteamAPI_RunCallbacks()
    finally:
        sw.SteamAPI_Shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
