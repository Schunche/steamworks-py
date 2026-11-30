"""Pong with the Steam overlay (Shift+Tab) when started from a terminal.

The game itself is pong.py, unchanged. This file only adds what the overlay needs:

  1. Valve's overlay library must be loaded when the process starts. Steam does that for games
     it launches; here (Linux) the script restarts itself with the library preloaded.
  2. The overlay draws inside OpenGL, so each finished frame is shown through OpenGL.

Run:   python pong_overlay.py      (Steam running; same arguments and keys as pong.py)

On Windows and macOS nothing is preloaded: there, start the game through Steam.
"""

import ctypes
import os
import sys
from pathlib import Path

import pygame

import pong

LIBRARY = Path.home() / ".steam/steam/ubuntu12_64/gameoverlayrenderer.so"
GL_RGBA, GL_UNSIGNED_BYTE = 0x1908, 0x1401


def preload_overlay() -> None:
    """Restart this script with the overlay library loaded, unless it already is."""
    if sys.platform != "linux" or "gameoverlayrenderer" in os.environ.get("LD_PRELOAD", ""):
        return
    if not LIBRARY.exists():
        print(f"Overlay library not found, no overlay: {LIBRARY}", file=sys.stderr)
        return
    env = dict(os.environ)
    env["LD_PRELOAD"] = f"{LIBRARY}:{env.get('LD_PRELOAD', '')}".rstrip(":")
    env["SteamAppId"] = env["SteamGameId"] = env["SteamOverlayGameId"] = str(pong.APP_ID)
    env.setdefault("SDL_VIDEODRIVER", "x11")  # the overlay hooks X11 (XWayland on Wayland)
    os.execve(sys.executable, [sys.executable, *sys.argv], env)


def show_frames_with_opengl() -> None:
    """Let pong.py draw to an ordinary surface, and copy it to an OpenGL window on flip()."""
    set_mode, flip = pygame.display.set_mode, pygame.display.flip
    canvas = None

    def opengl_set_mode(size):
        nonlocal canvas
        set_mode(size, pygame.OPENGL | pygame.DOUBLEBUF)
        canvas = pygame.Surface(size)
        return canvas

    def opengl_flip():
        library = "opengl32" if sys.platform == "win32" else (
            "/System/Library/Frameworks/OpenGL.framework/OpenGL" if sys.platform == "darwin"
            else "libGL.so.1")
        gl = ctypes.CDLL(library)
        gl.glRasterPos2f.argtypes = [ctypes.c_float] * 2
        gl.glRasterPos2f(-1.0, -1.0)  # bottom left corner
        # OpenGL rows run bottom to top, hence the "flipped" argument.
        pixels = pygame.image.tobytes(canvas, "RGBA", True)
        gl.glDrawPixels(*canvas.get_size(), GL_RGBA, GL_UNSIGNED_BYTE, pixels)
        flip()  # the overlay draws itself during this call

    pygame.display.set_mode, pygame.display.flip = opengl_set_mode, opengl_flip


if __name__ == "__main__":
    preload_overlay()
    show_frames_with_opengl()
    sys.exit(pong.main())
