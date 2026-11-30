# Steam Pong (pygame-ce, 2 players)

A small two-player Pong that shows the usual multiplayer recipe: a **lobby** to meet
(`ISteamMatchmaking`), then **messages** to play (`ISteamNetworkingMessages`, peer to peer over
Valve's relay, no server of your own). Everything is in one commented file, `pong.py`.

```sh
pip install pygame-ce        # example-only dependency
python pong.py               # Steam running and logged in, app ID 480
python pong.py --practice    # vs a bot, no Steam needed
python pong_overlay.py       # the same game with the Steam overlay (Shift+Tab)
```

`pong_overlay.py` runs `pong.py` unchanged, but shows it through OpenGL and, on Linux, restarts
itself with Valve's overlay library preloaded (path under `~/.steam/steam`). Use it for the
overlay's invite dialog (**I** while hosting). On Windows and macOS the overlay still needs the
game to be started through Steam.

Player A presses **H** (host). Player B presses **J** (find lobbies) and picks the host with a number
key, or joins from the Steam friends list ("Join Game" on the host, which also works from an invite via **I**; the overlay part often isn't
available, see the [pygame_game](../pygame_game/README.md) note). W/S or Up/Down move your paddle.

The host runs the game and sends the state every frame; the guest sends its key presses.
Read the wiki page [Multiplayer](https://github.com/Schunche/steamworks-py/wiki/Multiplayer) for
the explanation.

Two players need **two different Steam accounts** on two machines (or one machine plus a second
computer): Steam does not allow the same account to be logged in twice. All lobbies from other
Spacewar (480) users carry the example's tag, so you will only see Pong lobbies.

**Tested (Linux x64, Python 3.15, headless `SDL_VIDEODRIVER=dummy`):** `--frames 600` (bot vs bot) runs
and quits, the menu and practice mode work offline, the game rules and message packing work, and every
Steam name the example uses resolves. **Not tested:** the lobby and networking code against a live
Steam client, and real two-player play.
