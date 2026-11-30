# steamworks-py

Python bindings for the [Steamworks SDK](https://partner.steamgames.com/doc/sdk),
generated from your own copy of the SDK.

> **Status: pre-alpha.** Core (`SteamAPI_*`, callbacks) and `ISteamUser` work; more interfaces coming.

## What it is

`steamworks-py` (PyPI: `steamworks-bindings`) turns the official Steamworks SDK into a compiled Python module.
The API mirrors the C++ API 1:1, so the Steamworks docs apply directly:

```python
import steamworks

steamworks.SteamAPI_Init()
print(steamworks.SteamUser().GetSteamID())
```

The SDK is **not** bundled. You download it from Valve and point the installer at it.

## Planned install

Requirements: Python 3.15+, a C++ compiler, and the latest Steamworks SDK
(download it from https://partner.steamgames.com/downloads/list; a free Steamworks account is required).

```sh
pip install steamworks-bindings
```

The installer looks for the SDK zip (or an extracted SDK folder) in the current directory
and `~/Downloads`, and uses the newest version it finds (with several SDKs it prints a note listing the others). To point it somewhere else,
set `STEAMWORKS_SDK` to the zip or folder:

```sh
STEAMWORKS_SDK=/path/to/steamworks_sdk_165.zip pip install steamworks-bindings
```

`STEAMWORKS_SDK` overrides auto-detection. Re-running `pip install` does not rebuild; to rebuild
against a new SDK use `pip install --force-reinstall --no-cache-dir steamworks-bindings`
(or `uv pip install --reinstall --no-cache steamworks-bindings`).

The module is built at install time against your SDK headers. If no SDK is found,
the error tells you exactly where to get it and what to run next.

## Platforms

Desktop platforms first.

| Platform | Status |
| --- | --- |
| Linux x64 | tested |
| Windows (x64, x86) | untested; supported in principle |
| macOS (arm64, x64) | untested; supported in principle |
| Linux arm64 | untested; supported in principle |

Reports from these platforms are welcome (open an issue). Android later.

## License

Apache-2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).

Not affiliated with or endorsed by Valve Corporation. Steam and Steamworks are
trademarks of Valve Corporation.
