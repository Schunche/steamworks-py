# Examples

Runnable scripts live in [`examples/`](https://github.com/Schunche/steamworks-py/tree/dev/examples). Both use app ID 480 (Spacewar); start Steam and log in first.

## `basic.py`

Initialises Steam, prints persona name, SteamID, friend count, app ID, languages, then requests the user's stats via a call result and prints an achievement state while pumping `SteamAPI_RunCallbacks()`.

```sh
python examples/basic.py
```

## `restart_via_steam.py`

Shows `SteamAPI_RestartAppIfNecessary` before init. Delete `steam_appid.txt` to see Steam relaunch the app.

```sh
python examples/restart_via_steam.py
```

## Snippets

Read and write a stat (the `type=` selector is explained in [API conventions](API-conventions#merged-overloads-and-the-type-getter)):

```python
stats = sw.SteamUserStats()
ok, wins = stats.GetStat("NumWins", type=int)
stats.SetStat("NumWins", wins + 1)
stats.StoreStats()
```

Unlock an achievement:

```python
stats.SetAchievement("ACH_WIN_ONE_GAME")
stats.StoreStats()
```

## Callbacks

```
python examples/callbacks.py
```

Registers a `CCallback` for the overlay and pumps `SteamAPI_RunCallbacks()`.

## Game server

```
python examples/game_server.py
```

Starts an anonymous game server with `SteamGameServer_InitEx` and waits until it is logged on.

## `pygame_game/`

A small pygame-ce game (click the target) with Steam init, a per-frame `SteamAPI_RunCallbacks()`, an achievement unlock, and a PyInstaller spec. See [Shipping your game](Shipping-your-game).

## `pong_multiplayer/`

Two-player Pong over Steam: a lobby (create, find, or join from an invite) plus `ISteamNetworkingMessages` for the game, with a host-authoritative ball. Needs two Steam accounts. See [Multiplayer](Multiplayer).
