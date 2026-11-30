"""Try to get the Steam overlay (Shift+Tab) into a script run from a terminal (Linux, app ID 480).

Steam only injects the overlay into games it launches, so on Linux this script restarts itself
with Valve's overlay library preloaded, and draws with OpenGL (which the overlay hooks into).

Run:   python overlay_test.py                (Steam running; press Shift+Tab; Esc quits)
Test:  python overlay_test.py --seconds 15   (also asks Steam to open the overlay, then quits)

The background is blue, and turns green while Steam reports the overlay as open.
Needs pygame-ce.
"""

import ctypes
import os
import sys
import time
from pathlib import Path

APP_ID = 480
LIBRARY = Path.home() / ".steam/steam/ubuntu12_64/gameoverlayrenderer.so"
GL_COLOR_BUFFER_BIT = 0x4000


def preload_overlay() -> None:
    """Restart this script with the overlay library loaded (it must be there from the start)."""
    if sys.platform != "linux" or "gameoverlayrenderer" in os.environ.get("LD_PRELOAD", ""):
        return
    if not LIBRARY.exists():
        sys.exit(f"Overlay library not found: {LIBRARY}")
    env = dict(os.environ)
    env["LD_PRELOAD"] = f"{LIBRARY}:{env.get('LD_PRELOAD', '')}".rstrip(":")
    env["SteamAppId"] = env["SteamGameId"] = env["SteamOverlayGameId"] = str(APP_ID)
    env.setdefault("SDL_VIDEODRIVER", "x11")  # the overlay hooks X11 (XWayland on Wayland)
    os.execve(sys.executable, [sys.executable, *sys.argv], env)


def main() -> int:
    preload_overlay()
    import pygame

    import steamworks as sw

    seconds = float(sys.argv[sys.argv.index("--seconds") + 1]) if "--seconds" in sys.argv else 0
    result, error = sw.SteamAPI_InitEx()
    if result != sw.ESteamAPIInitResult.k_ESteamAPIInitResult_OK:
        print(f"SteamAPI_InitEx failed: {error}", file=sys.stderr)
        return 1

    active = False
    activations = 0

    def on_overlay(param: sw.GameOverlayActivated_t) -> None:
        nonlocal active, activations
        active = bool(param.m_bActive)
        activations += active
        print("Overlay active:", active, flush=True)

    callback = sw.CCallback(sw.GameOverlayActivated_t, on_overlay)  # keep a reference
    pygame.init()
    pygame.display.set_mode((800, 600), pygame.OPENGL | pygame.DOUBLEBUF)
    pygame.display.set_caption("Steam overlay test: press Shift+Tab")
    gl = ctypes.CDLL("libGL.so.1" if sys.platform == "linux" else "opengl32")
    gl.glClearColor.argtypes = [ctypes.c_float] * 4
    clock = pygame.time.Clock()

    start = time.monotonic()
    enabled = requested = False
    try:
        running = True
        while running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT or (
                        event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE):
                    running = False
            sw.SteamAPI_RunCallbacks()
            if not enabled and sw.SteamUtils().IsOverlayEnabled():
                enabled = True
                print(f"Overlay enabled after {time.monotonic() - start:.1f} s", flush=True)
            if seconds:
                elapsed = time.monotonic() - start
                if not requested and elapsed > seconds / 2:
                    requested = True
                    sw.SteamFriends().ActivateGameOverlay("Friends")
                running = running and elapsed < seconds
            gl.glClearColor(0.1, 0.5 if active else 0.1, 0.1 if active else 0.4, 1.0)
            gl.glClear(GL_COLOR_BUFFER_BIT)
            pygame.display.flip()  # the overlay draws itself during this call
            clock.tick(60)
    finally:
        callback.Unregister()
        pygame.quit()
        sw.SteamAPI_Shutdown()
    print(f"Overlay enabled: {enabled}, opened {activations} time(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
