"""Start a game server and pump its callbacks. Uses app ID 480 (Spacewar); needs network access."""

import sys
import time

import steamworks as sw


def main() -> int:
    result, error = sw.SteamGameServer_InitEx(0, 27015, 27016, sw.EServerMode.eServerModeNoAuthentication, "1.0.0.0")
    if result != sw.ESteamAPIInitResult.k_ESteamAPIInitResult_OK:
        print(f"SteamGameServer_InitEx failed: {error}", file=sys.stderr)
        return 1
    gs = sw.SteamGameServer()
    gs.SetProduct("480")
    gs.SetGameDescription("steamworks-py example")
    gs.LogOnAnonymous()
    for _ in range(100):
        sw.SteamGameServer_RunCallbacks()
        if gs.BLoggedOn():
            print("Logged on as", gs.GetSteamID())
            break
        time.sleep(0.1)
    sw.SteamGameServer_Shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
