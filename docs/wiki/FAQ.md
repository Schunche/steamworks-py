# FAQ

**Do I need a Steam Web API key?**
No. This binds the Steamworks C++ SDK (talks to the running Steam client), not the Web API.

**Why isn't the SDK included?**
Valve requires a (free) partner login to download it and its terms don't allow redistribution. steamworks-py never ships or downloads the SDK, headers or binaries; it builds against your copy.

**Which SDK version?**
Only the latest (currently 1.65). If a newer one appears, rebuild with it.

**Which Python versions?**
3.15 and newer.

**Which platforms?**
Windows 32/64, Linux 32/64/arm64, macOS. Android is planned.

**Is it async?**
No. Callbacks and call results run synchronously inside `SteamAPI_RunCallbacks()`.

**Why are some names different from the C++ API?**
They aren't, except where the flat API split an overload (merged back, e.g. `GetStat` with `type=`) and out-parameters, which are returned. See [API conventions](API-conventions).

**Can I test without my own game?**
Yes: use app ID 480 (Spacewar).

**Is it on PyPI?**
Yes, as `steamworks-bindings`; the import name is `steamworks`.

**Why does Shift+Tab not open the Steam overlay?**
The overlay only appears when Steam launches the game (on Linux, also only with OpenGL or Vulkan rendering). See [Troubleshooting](Troubleshooting#shifttab-does-not-open-the-steam-overlay).

**Can I write a game server with it?**
`ISteamGameServer*` is bound.

**I installed a new SDK; how do I rebuild?**
Re-running `pip install` does not rebuild. Use `pip install --force-reinstall --no-cache-dir steamworks-bindings` (or `uv pip install --reinstall --no-cache steamworks-bindings`). See [Installation](Installation#rebuilding-against-a-new-sdk).

**Which SDK is used when I have several?**
The newest one found; the build prints a note listing the others. Set `STEAMWORKS_SDK` to choose a specific one.
