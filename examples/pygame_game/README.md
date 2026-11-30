# Click the Target (pygame-ce example)

A tiny game that initialises Steam, shows your persona name, runs
`SteamAPI_RunCallbacks()` each frame, and unlocks Spacewar's `ACH_WIN_ONE_GAME`
after 10 hits. If Steam isn't running it plays offline.

```sh
pip install pygame-ce        # example-only dependency, not needed by steamworks-py
python game.py               # Steam running and logged in
```

In development it writes `steam_appid.txt` (480) next to where you run it.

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

**Untested:** the build was written without a display or Python 3.15 available, so
only syntax was checked; the PyInstaller spec has not been run.
