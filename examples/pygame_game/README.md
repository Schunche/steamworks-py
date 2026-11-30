# Click the Target (pygame-ce example)

A tiny game that initialises Steam, shows your persona name, runs
`SteamAPI_RunCallbacks()` each frame, and unlocks Spacewar's `ACH_WIN_ONE_GAME`
after 10 hits. If Steam isn't running it plays offline.

```sh
pip install pygame-ce        # example-only dependency, not needed by steamworks-py
python game.py               # Steam running and logged in
```

In development it writes `steam_appid.txt` (480) next to where you run it.

## Steam overlay (Shift+Tab)

Not expected to work here: Steam only injects the overlay into games it launches, and on Linux
only into OpenGL or Vulkan rendering, while this example draws with software surfaces. See
[Troubleshooting](https://github.com/Schunche/steamworks-py/wiki/Troubleshooting#shifttab-does-not-open-the-steam-overlay)
for ways to try it.

## Packaging

```sh
pip install pyinstaller
pyinstaller game.spec
```

`game.spec` copies the compiled `steamworks` module and the Steam runtime library
(`steam_api64.dll`, `libsteam_api.so` or `libsteam_api.dylib`) into the build.
Frozen builds do **not** use `steam_appid.txt`; they call
`SteamAPI_RestartAppIfNecessary(APP_ID)`, which only works with your own real app ID
(480 relaunches Spacewar). See the wiki page "Shipping your game".

**Tested (Linux x64, Python 3.15, headless with `SDL_VIDEODRIVER=dummy`):** the game runs offline,
reaches 10 hits and quits with `python game.py --frames 60` (the flag makes it click the target
by itself), and `pyinstaller game.spec` builds a working `ClickTheTarget` that bundles
`libsteam_api.so`. With a live Steam client (Linux x64), `--frames 300` unlocks the achievement.
Not tested: Windows/macOS.
