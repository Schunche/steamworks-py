# Troubleshooting

## `SteamAPI_Init` fails / returns False

Check in order:

1. **Steam is not running**, or not logged in. Start Steam first. `sw.SteamAPI_IsSteamRunning()` tells you.
2. **No app ID.** Create `steam_appid.txt` (containing `480`) in the working directory, or launch via Steam.
3. Use `SteamAPI_InitEx()`: its second return value is a readable error message.
4. The account must own the app (Spacewar 480 is free to everyone).

## "Failed to connect with local Steam Client process" / IPC pipe error

The game cannot talk to the Steam client. Common causes:

- Steam isn't running, or was started as a different user or with different privileges (e.g. one as administrator, the other not). Run both the same way.
- Linux / Flatpak / Snap Steam: the sandbox can hide Steam's IPC pipe. Run Python inside the same environment or use the native Steam.
- Steam is still starting up: wait until you see the library window, then retry.

## Interfaces return `None`

`SteamUser()` and friends return `None` before a successful `SteamAPI_Init*`. Check the init result.

## Callbacks never fire

You must call `SteamAPI_RunCallbacks()` regularly, and keep a reference to your `CCallback` / `CCallResult` object.

## Pylance / Pyright shows unknown import symbol

The `.pyi` stubs are generated at build time and installed next to the module. Make sure your editor is using the **same interpreter** you installed steamworks-py into (VS Code: *Python: Select Interpreter*). If it still lags, restart the language server. Don't run from a source checkout's `src/`: it has no generated stubs.

## Shift+Tab does not open the Steam overlay

The overlay is not part of steamworks-py: the Steam client injects it into games **it launches**. A script run from a terminal or IDE has no overlay, although init, callbacks and achievements work. On Linux it also draws only into **OpenGL or Vulkan** rendering, so the [pygame example](https://github.com/Schunche/steamworks-py/tree/dev/examples/pygame_game), which draws with plain software surfaces, is not expected to show it.

To try it (untested with this project):

- In Steam, use **Games → Add a Non-Steam Game to My Library**, point it at your Python executable, put the full path of your script in the launch options, set the start folder to the one holding `steam_appid.txt`, and start it from Steam.
- Or, on Linux, preload the overlay library from your Steam folder (the path depends on how Steam is installed):

  ```sh
  SteamAppId=480 SteamGameId=480 LD_PRELOAD="$HOME/.steam/steam/ubuntu12_64/gameoverlayrenderer.so" python game.py
  ```

Either way the window must render through OpenGL or Vulkan. For pygame, setting `SDL_FRAMEBUFFER_ACCELERATION=opengl` or creating an `OPENGL` display may be enough.

## Build problems

See [Installation](Installation#guided-errors): the installer prints what is missing (SDK, compiler) and the next command to run. If you downloaded a new SDK, delete the old zip or set `STEAMWORKS_SDK` explicitly.

## Windows: build fails with `exit code 9009` / `is not recognized as an internal or external command`

Seen when your user name or project path contains non-ASCII characters (e.g. `C:\Users\Ádám\...`): MSBuild/cmd mangles them to `?`. The build no longer uses the step that triggered this, but other tools can still choke on such paths. Workaround: use an ASCII-only project path and cache, e.g.

```powershell
mkdir C:\work; cd C:\work   # clone/extract the project here
$env:UV_CACHE_DIR = "C:\uvcache"   # uv's build env otherwise lives under your profile
```

## Silencing output

The wrapper prints nothing at runtime. Lines such as breakpad/minidump messages come from Valve's `libsteam_api` and cannot be turned off by the wrapper.

At build time, set `STEAMWORKS_QUIET=1` to hide the `steamworks-py:` progress messages and the codegen summary (errors are always shown):

```
STEAMWORKS_QUIET=1 pip install steamworks-bindings
```
