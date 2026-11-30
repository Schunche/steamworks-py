"""Register a callback and run the pump (Spacewar, app ID 480). Start Steam first."""

import sys
import time

import steamworks as sw


def on_overlay(param: sw.GameOverlayActivated_t) -> None:
    print("Overlay active:", bool(param.m_bActive))


def main() -> int:
    result, error = sw.SteamAPI_InitEx()
    if result != sw.ESteamAPIInitResult.k_ESteamAPIInitResult_OK:
        print(f"SteamAPI_InitEx failed: {error}", file=sys.stderr)
        return 1
    cb = sw.CCallback(sw.GameOverlayActivated_t, on_overlay)  # keep a reference
    print("Press Shift+Tab in-game to toggle the overlay. Running for 10 s.")
    end = time.time() + 10
    while time.time() < end:
        sw.SteamAPI_RunCallbacks()  # handlers run here, on this thread
        time.sleep(0.05)
    cb.Unregister()
    sw.SteamAPI_Shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
