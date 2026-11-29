# API conventions

The goal is **no differences** from the C++ API, so the official [Steamworks docs](https://partner.steamgames.com/doc/api) apply. The few deliberate adaptations are listed here.

## Names

Function, method, struct, enum and constant names are exactly the C++ names: `SteamAPI_Init`, `SteamUser()`, `ISteamUserStats.StoreStats`, `EResult.k_EResultOK`, `k_uAppIdInvalid`, `UserStatsReceived_t`. Constants are available both flat (`sw.k_EResultOK`) and via their enum (`sw.EResult.k_EResultOK`).

## Out-parameters become return values

C++ out-parameters are returned instead. If the function also returns a value, you get a tuple `(return_value, out1, out2, ...)`:

```python
ok, achieved = stats.GetUserAchievement(steam_id, "ACH_WIN_ONE_GAME")
result, error = sw.SteamAPI_InitEx()
```

Output arrays (pointer + count) are returned as Python **lists**; input arrays are passed as lists.

## Merged overloads and the `type=` getter

The flat C API splits some overloads by type (`GetStatInt32` / `GetStatFloat`). They are merged back into one method. Out-parameter getters take a trailing **`type=`** argument that selects the output type, and return `(ok, value)`:

```python
import ctypes

ok, wins   = stats.GetStat("NumWins", type=int)
ok, ratio  = stats.GetStat("FeetTraveled", type=float)
ok, wins   = stats.GetStat("NumWins", type=ctypes.c_int32)   # ctypes types work too
ok, dist   = stats.GetStat("FeetTraveled", type=ctypes.c_float)
```

`type=` accepts `int`, `float`, or a ctypes integer/float type (`c_int32`, `c_int64`, `c_uint32`, `c_float`, `c_double`, ...). **Only the `type=` selector accepts ctypes**; there is no ctypes out-parameter form. Setters dispatch on the argument type: `stats.SetStat("NumWins", 5)` vs `stats.SetStat("FeetTraveled", 1.5)`.

The generated `.pyi` stubs and each method's docstring show the exact signature.

## SteamID and GameID

`CSteamID` and `CGameID` are hand-written classes: `CSteamID(76561197960287930)`, `.GetAccountID()`, `.IsValid()`, `int(steam_id)`, `==`. `CGameID(480).AppID()`.

## Callbacks and call results

Everything is synchronous. Handlers run inside `SteamAPI_RunCallbacks()`.

**Callbacks** (`STEAM_CALLBACK` in C++), called every time the event fires:

```python
cb = sw.CCallback(sw.GameOverlayActivated_t, on_overlay)   # on_overlay(param)
cb.Unregister()
```

**Call results** (`CCallResult` in C++), called once when an async call finishes:

```python
call = stats.RequestUserStats(steam_id)
cr = sw.CCallResult(sw.UserStatsReceived_t)
cr.Set(call, on_stats)          # on_stats(param, bIOFailure)
```

If `bIOFailure` is `True`, `param` may be `None`. Keep a reference to the `CCallback` / `CCallResult` object, otherwise it can be garbage-collected. Also available: `IsActive()`, `Cancel()`, `IsRegistered()`.

## Hooks

Function-pointer APIs such as `SetWarningMessageHook` accept a Python callable. The hook is **queued** and delivered from `SteamAPI_RunCallbacks()`, never from Steam's internal threads.

## Matchmaking `*Response` interfaces

`ISteamMatchmakingServerListResponse` and friends (ping, players, rules, server-friends responses) are subclassable Python classes backed by a C++ shim. Override their methods and pass an instance to the matching request.

## Not available

Methods whose types are missing from the public SDK are unsupported by design. `ISteamClient` is not bound. `ISteamGameServer*` is bound: use `SteamGameServer_InitEx` and `SteamGameServer_RunCallbacks`.

## Docstrings

Docs in hovers and `.pyi` stubs are extracted at build time from the comments in your own SDK headers; we never ship Valve's text.

## Messages, hooks and matchmaking

`SteamNetworkingMessage_t` results are owned wrappers that release themselves. Hooks (warning, debug output, global callbacks) and the `ISteamMatchmaking*Response` objects (any Python object with the interface's methods) are delivered from `SteamAPI_RunCallbacks()`, never on a Steam thread.
