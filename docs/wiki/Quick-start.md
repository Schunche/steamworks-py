# Quick start

## 1. Steam and the app ID

Steam must be **running and logged in**. While developing, tell Steam which app you are by creating a `steam_appid.txt` in the working directory containing just the app ID. Use **480** (Spacewar), Valve's public test app:

```
480
```

Do not ship `steam_appid.txt` with a real game.

## 2. Minimal program

```python
import sys, time
import steamworks as sw

result, error = sw.SteamAPI_InitEx()
if result != sw.ESteamAPIInitResult.k_ESteamAPIInitResult_OK:
    sys.exit(f"Steam init failed: {error}")

try:
    print("Hello,", sw.SteamFriends().GetPersonaName())
    print("SteamID:", sw.SteamUser().GetSteamID())

    # Main loop: call RunCallbacks regularly (once per frame in a game).
    for _ in range(100):
        sw.SteamAPI_RunCallbacks()
        time.sleep(0.05)
finally:
    sw.SteamAPI_Shutdown()
```

- `SteamAPI_Init()` also exists and returns a bool. `SteamAPI_InitEx()` returns `(result, error_message)`, which is more helpful.
- Interface accessors (`SteamUser()`, `SteamFriends()`, `SteamUserStats()`, ...) return `None` before a successful init.
- **Call `SteamAPI_RunCallbacks()` regularly.** All callbacks and call-result handlers run inside it, on your thread. There is no asyncio and no background thread.
- Always call `SteamAPI_Shutdown()` when done.

## 3. RestartAppIfNecessary (shipped games)

A real game should make sure it was launched through Steam. Call this **before** init and exit if it returns `True`:

```python
if sw.SteamAPI_RestartAppIfNecessary(480):   # your app ID
    sys.exit(0)  # Steam is relaunching the game
```

It returns `False` while a `steam_appid.txt` is present, so delete that file to test the restart. It only works for apps the logged-in account owns.

## 4. Reacting to events

```python
cb = sw.CCallback(sw.GameOverlayActivated_t,
                  lambda p: print("overlay active:", p.m_bActive))
```

See [API conventions](API-conventions#callbacks-and-call-results) for callbacks and async call results.
