# Multiplayer

How the pieces of Steam multiplayer fit together, using the
[`pong_multiplayer`](https://github.com/Schunche/steamworks-py/tree/dev/examples/pong_multiplayer)
example. A small game uses a **lobby** to gather players, then **networking messages** for gameplay.

## 1. Lobby (`ISteamMatchmaking`)

A lobby is a small room hosted by Steam where players meet and share data. All lobby calls are
asynchronous: they return a call handle, and you attach a `CCallResult` to get the answer while you
pump `SteamAPI_RunCallbacks()`.

```python
done = sw.CCallResult(sw.LobbyCreated_t)           # keep a reference!
call = sw.SteamMatchmaking().CreateLobby(sw.ELobbyType.k_ELobbyTypePublic, 2)
done.Set(call, lambda result, io_failure: print("lobby", result.m_ulSteamIDLobby))
```

* **Host:** `CreateLobby`, then `SetLobbyData(lobby, "key", "value")` to tag it.
* **Find:** `AddRequestLobbyList...Filter` (set before every search), `RequestLobbyList`, then
  `GetLobbyByIndex` in the `LobbyMatchList_t` result. Always filter on your own tag: app 480 is
  shared with everyone testing.
* **Join:** `JoinLobby(CSteamID(id))`; the answer is a `LobbyEnter_t` call result.
* **Friends:** `ActivateGameOverlayInviteDialog(lobby)` sends an invite; the friend's click arrives as
  the `GameLobbyJoinRequested_t` callback (needs the Steam overlay).
* **Who is in:** `GetNumLobbyMembers` / `GetLobbyMemberByIndex`; the `LobbyChatUpdate_t` callback
  says when someone joins or leaves.

## 2. Messages (`ISteamNetworkingMessages`)

Once you know the other player's SteamID you can message them directly. No connection setup is
needed (the first send opens a session), and Valve's relay hides IP addresses and gets through NATs.

```python
ident = sw.SteamNetworkingIdentity()
ident.SetSteamID64(other_steam_id)
flags = sw.k_nSteamNetworkingSend_Unreliable | sw.k_nSteamNetworkingSend_AutoRestartBrokenSession
sw.SteamNetworkingMessages().SendMessageToUser(ident, b"hello", flags, 0)   # channel 0

for msg in sw.SteamNetworkingMessages().ReceiveMessagesOnChannel(0, 32):    # each frame
    print(msg.GetData())
```

* **Unreliable** is right for fast-changing data (positions): a newer packet follows anyway. Use
  `k_nSteamNetworkingSend_Reliable` for things that must arrive, in order (chat, "game over").
* A stranger's first message triggers `SteamNetworkingMessagesSessionRequest_t`; call
  `AcceptSessionWithUser` only for players you expect (the lobby members).
* Pack data with `struct`; start every message with a type letter.

## 3. Who decides what

The Pong example is **host-authoritative**: the host simulates the game (ball, scores) and sends the
state 60 times a second; the guest only sends its key presses and draws what it receives. This is the
simplest design that cannot get out of sync. Real games add prediction to hide lag; this one doesn't.

## Other building blocks

* **Dedicated servers** (`ISteamGameServer`): headless servers listed in Steam's server browser, see
  `examples/game_server.py`.
* **Voice** (`ISteamUser`): `StartVoiceRecording` / `GetVoice` / `DecompressVoice`.

## Trying it

You need two Steam accounts on two machines, since one account can't be logged in twice. Status:
the example's lobby and networking code has not yet been tested against a live Steam client.
