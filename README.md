# steamworks-py

Python bindings for the [Steamworks SDK](https://partner.steamgames.com/doc/sdk),
generated from your own copy of the SDK.

> **Status: planning / pre-alpha.** Nothing is usable yet.

## What it is

`steamworks-py` turns the official Steamworks SDK into a compiled Python module.
The API mirrors the C++ API 1:1, so the Steamworks docs apply directly:

```python
import steamworks

steamworks.SteamAPI_Init()
print(steamworks.SteamUser().GetSteamID())
```

The SDK is **not** bundled. You download it from Valve and point the installer at it.

## Planned install

Requirements: Python 3.15+, a C++ compiler, and the latest Steamworks SDK.

```sh
STEAMWORKS_SDK=/path/to/steamworks_sdk pip install steamworks-py
```

The module is built at install time against your SDK headers.

## Platforms

Windows, Linux and macOS first. Android later.

## License

Apache-2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).

Not affiliated with or endorsed by Valve Corporation. Steam and Steamworks are
trademarks of Valve Corporation.
