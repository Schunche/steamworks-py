# Shipping your game

How a game built with steamworks-py gets onto Steam. This is a high-level outline; Valve's docs are the authority.

## 1. Steamworks partner account and app ID

Sign up at <https://partner.steamgames.com/> (identity checks and a one-time app fee per game). Creating an app gives you an **app ID** and access to the store page, depots, builds and achievements/stats config. Until then, use 480 (Spacewar) for testing. Achievements and stats you use in code must be defined in the Steamworks partner site for your app and published.

## 2. Package your Python game

Users shouldn't need Python. Freeze the game with **PyInstaller** (or **Nuitka**, which compiles to a native executable; it works similarly but isn't covered by the example).

```sh
pip install pyinstaller
pyinstaller game.spec
```

The compiled steamworks module is a native extension, and it needs **Valve's `steam_api` library next to it**:

| OS | Library |
|---|---|
| Windows 64-bit | `steam_api64.dll` |
| Windows 32-bit | `steam_api.dll` |
| Linux | `libsteam_api.so` |
| macOS | `libsteam_api.dylib` |

The install puts this library inside the `steamworks` package folder. Make sure your frozen build contains the `_steamworks` extension and that library (see [`examples/pygame_game/game.spec`](https://github.com/Schunche/steamworks-py/tree/dev/examples/pygame_game)). Build on each target OS; extensions are not cross-compiled.

Redistributing `steam_api` is permitted for Steam games under Valve's Steamworks terms; the SDK itself, headers and docs are not. Check the current agreement.

## 3. Do not ship `steam_appid.txt`

That file is for development. Remove it from release builds.

## 4. RestartAppIfNecessary

Call it before init, using your real app ID, and exit if it returns `True`. This ensures the game always runs through Steam (overlay, ownership checks, DRM-style protection):

```python
if sw.SteamAPI_RestartAppIfNecessary(YOUR_APP_ID):
    sys.exit(0)
```

## 5. Upload with SteamPipe

1. In the partner site, set up a **depot** and launch options for your app (executable name, OS).
2. Download the **ContentBuilder** tool from the Steamworks SDK (`sdk/tools/ContentBuilder`).
3. Put your frozen build folder in the content directory and fill in the `app_build` and `depot_build` VDF scripts with your app and depot IDs.
4. Run `steamcmd` (bundled with ContentBuilder) with `+run_app_build`, logging in with a partner build account.
5. In the partner site, set the uploaded build live on a branch (e.g. `default`) and publish.

See Valve's *SteamPipe* and *Uploading to Steam* docs for details.

## 6. Test

Install the game through Steam on a second account/machine if you can, and confirm it starts via Steam, the overlay appears, and achievements unlock.

> The example game and spec have not been tested on a real packaged build yet; treat this page as a starting point.
