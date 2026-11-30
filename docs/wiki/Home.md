# steamworks-py

Python bindings for the [Steamworks SDK](https://partner.steamgames.com/doc/sdk), built from **your own copy of the SDK**. The API mirrors the C++ API 1:1, so Valve's Steamworks docs apply directly.

```python
import steamworks as sw

sw.SteamAPI_Init()
print(sw.SteamUser().GetSteamID())
```

> **Status: pre-alpha.** The API may still change.

## Pages

- [Installation](Installation)
- [Quick start](Quick-start)
- [API conventions](API-conventions)
- [Examples](Examples)
- [Multiplayer](Multiplayer)
- [Troubleshooting](Troubleshooting)
- [Shipping your game](Shipping-your-game)
- [FAQ](FAQ)

## What is implemented

| Area | Status |
|---|---|
| `SteamAPI_*` core (init, shutdown, RunCallbacks, RestartAppIfNecessary) | working |
| Callbacks and call results (`CCallback`, `CCallResult`) | working |
| `ISteamUser`, `ISteamUserStats` | working |
| All other client interfaces (friends, apps, utils, matchmaking, UGC, inventory, networking, input, ...) | bound |
| Matchmaking `*Response` interfaces | bound via a C++ shim |
| `ISteamGameServer*` | done |
| `ISteamClient` | not bound |
| Android | planned |
| Optional C++ compiler installer script | done |

Only the desktop platforms are targeted first. Only the latest SDK (currently 1.65) is supported.

| Platform | Status |
| --- | --- |
| Linux x64 | tested |
| Windows (x64, x86) | untested; supported in principle |
| macOS (arm64, x64) | untested; supported in principle |
| Linux arm64 | untested; supported in principle |

Reports from these platforms are welcome (open an issue). Android later.


"Bound" means the code is generated and compiled; real-world testing so far is mostly against Spacewar (app ID 480), so expect rough edges and please report them.

## Licence

Apache-2.0. Not affiliated with or endorsed by Valve Corporation. Steam and Steamworks are trademarks of Valve Corporation.
