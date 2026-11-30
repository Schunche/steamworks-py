"""Pong over Steam: a 2-player pygame-ce game using a lobby and Steam networking.

How it works (read top to bottom, it is meant to be a tutorial):

  1. LOBBY  (ISteamMatchmaking)    Player A hosts a lobby. Player B finds it in the lobby
                                   list, or joins from a Steam friend invite.
  2. NETWORK (ISteamNetworkingMessages)  Once both are in the lobby they exchange small
                                   messages directly (peer to peer over Valve's relay).
  3. GAME                          The HOST runs the whole game (ball, scores) and sends the
                                   state 60x per second. The GUEST only sends its key presses.

Run:   python pong.py              (Steam running and logged in, app ID 480)
       python pong.py --practice   (play the bot, no Steam needed)
Test:  python pong.py --frames 600 (bot vs bot, then quits; works headless)

Menu keys:  H host a lobby   J find lobbies   P practice vs bot   Esc quit
Friends:    the host appears in Steam friends with "Join Game"; see docs/wiki/Multiplayer.md
In game:    W/S or Up/Down move your paddle.
"""

import struct
import sys
from pathlib import Path

import pygame

APP_ID = 480                  # Spacewar. Replace with your own app ID when you ship.
LOBBY_KEY = "steamworks_py_pong"  # lobby data tag, so we only list OUR game's lobbies
CHANNEL = 0                   # networking channel (a "port"); we only need one

W, H = 640, 480
PADDLE_W, PADDLE_H, PADDLE_SPEED = 10, 80, 320.0
BALL_SIZE, BALL_START_SPEED = 12, 280.0
POINTS_TO_WIN = 5

# --- Wire format -------------------------------------------------------------------------
# Every message starts with one letter that says what it is.
#   "I" + int8 direction (-1 up, 0 stay, 1 down)       guest -> host   (input)
#   "S" + ball x, ball y, left y, right y, score L, R   host  -> guest  (state)
INPUT = struct.Struct("<cb")
STATE = struct.Struct("<c4f2B")


class Pong:
    """The game rules. No pygame, no Steam: just numbers, so it is easy to test.

    Only the host (or the practice mode) ever calls step(); the guest just copies the
    values it receives into the same attributes and draws them.
    """

    def __init__(self) -> None:
        self.left_y = self.right_y = (H - PADDLE_H) / 2
        self.score = [0, 0]
        self.serve(1)

    def serve(self, direction: int) -> None:
        self.ball_x, self.ball_y = W / 2, H / 2
        self.vx, self.vy = BALL_START_SPEED * direction, 120.0

    @property
    def winner(self) -> int | None:
        for side in (0, 1):
            if self.score[side] >= POINTS_TO_WIN:
                return side
        return None

    def step(self, dt: float, left_dir: int, right_dir: int) -> None:
        """Advance the game by dt seconds. *_dir is -1 (up), 0 or 1 (down)."""
        if self.winner is not None:
            return
        self.left_y = min(max(self.left_y + left_dir * PADDLE_SPEED * dt, 0), H - PADDLE_H)
        self.right_y = min(max(self.right_y + right_dir * PADDLE_SPEED * dt, 0), H - PADDLE_H)
        self.ball_x += self.vx * dt
        self.ball_y += self.vy * dt
        if self.ball_y <= 0 or self.ball_y >= H - BALL_SIZE:  # bounce off top and bottom
            self.vy = -self.vy
            self.ball_y = min(max(self.ball_y, 0), H - BALL_SIZE)
        # Paddles sit at x = 20 (left) and x = W - 20 - PADDLE_W (right).
        for paddle_x, paddle_y, moving_toward in (
            (20, self.left_y, self.vx < 0),
            (W - 20 - PADDLE_W, self.right_y, self.vx > 0),
        ):
            hit = pygame.Rect(paddle_x, paddle_y, PADDLE_W, PADDLE_H).colliderect(
                pygame.Rect(self.ball_x, self.ball_y, BALL_SIZE, BALL_SIZE))
            if hit and moving_toward:
                offset = (self.ball_y + BALL_SIZE / 2) - (paddle_y + PADDLE_H / 2)
                self.vx = -self.vx * 1.05                 # speed up a little each hit
                self.vy = offset / (PADDLE_H / 2) * 250   # steer by where it hit the paddle
        if self.ball_x < -BALL_SIZE:       # left player missed: right scores
            self.score[1] += 1
            self.serve(-1)
        elif self.ball_x > W:              # right player missed: left scores
            self.score[0] += 1
            self.serve(1)

    def pack(self) -> bytes:
        return STATE.pack(b"S", self.ball_x, self.ball_y, self.left_y, self.right_y,
                          *self.score)

    def unpack(self, data: bytes) -> None:
        _, self.ball_x, self.ball_y, self.left_y, self.right_y, *self.score = STATE.unpack(data)


def bot_direction(paddle_y: float, ball_y: float) -> int:
    """A very simple opponent: follow the ball."""
    centre = paddle_y + PADDLE_H / 2
    return 0 if abs(centre - ball_y) < 10 else (1 if ball_y > centre else -1)


# --- Steam ---------------------------------------------------------------------------------

def init_steam():
    """Return the steamworks module, or None if Steam isn't available (offline)."""
    try:
        import steamworks as sw
    except ImportError:
        print("steamworks is not installed, practice mode only.", file=sys.stderr)
        return None
    # In development steam_appid.txt makes Steam use app 480. Shipped builds must NOT
    # contain it; they use SteamAPI_RestartAppIfNecessary instead (see pygame_game).
    appid_file = Path.cwd() / "steam_appid.txt"
    if not appid_file.exists():
        appid_file.write_text(f"{APP_ID}\n")
    result, error = sw.SteamAPI_InitEx()
    if result != sw.ESteamAPIInitResult.k_ESteamAPIInitResult_OK:
        print(f"Steam unavailable, practice mode only: {error}", file=sys.stderr)
        return None
    return sw


class Lobby:
    """Everything Steam-related: the lobby, who is in it, and sending messages."""

    def __init__(self, sw) -> None:
        self.sw = sw
        self.matchmaking = sw.SteamMatchmaking()
        self.messages = sw.SteamNetworkingMessages()
        self.me = sw.SteamUser().GetSteamID().ConvertToUint64()
        self.lobby_id = 0          # 0 = not in a lobby
        self.is_host = False
        self.found: list[tuple[int, str]] = []   # (lobby id, host name) from a search
        self.status = ""           # short text for the screen
        self.opponent = 0          # SteamID64 of the other player, 0 = nobody yet
        # Call results fire once for an async request; keep a reference or they are lost.
        self._created = sw.CCallResult(sw.LobbyCreated_t)
        self._joined = sw.CCallResult(sw.LobbyEnter_t)
        self._listed = sw.CCallResult(sw.LobbyMatchList_t)
        # Callbacks fire every time Steam tells us something. Also keep references.
        self._callbacks = [
            # Someone left or joined: look at the member list again.
            sw.CCallback(sw.LobbyChatUpdate_t, lambda p: self.refresh_opponent()),
            # We accepted an invite / clicked "Join Game" while the game is running.
            sw.CCallback(sw.GameLobbyJoinRequested_t,
                         lambda p: self.join(p.m_steamIDLobby.ConvertToUint64())),
            # A stranger wants to message us. Only accept our opponent.
            sw.CCallback(sw.SteamNetworkingMessagesSessionRequest_t, self._on_session_request),
        ]

    # -- lobby ---------------------------------------------------------------------------
    def host(self) -> None:
        sw = self.sw
        self.status = "Creating lobby..."
        # Public so it shows up in other players' searches; max 2 members.
        call = self.matchmaking.CreateLobby(sw.ELobbyType.k_ELobbyTypePublic, 2)
        self._created.Set(call, self._on_created)

    def _on_created(self, p, io_failure: bool) -> None:
        if io_failure or p is None or p.m_eResult != self.sw.EResult.k_EResultOK:
            self.status = "Could not create a lobby."
            return
        self.lobby_id, self.is_host = p.m_ulSteamIDLobby, True
        lobby = self.sw.CSteamID(self.lobby_id)
        self.matchmaking.SetLobbyData(lobby, LOBBY_KEY, "1")  # tag it as ours
        self.matchmaking.SetLobbyData(lobby, "host", self.sw.SteamFriends().GetPersonaName())
        # Rich presence key "connect" makes Steam show "Join Game" on our entry in friends'
        # lists. When a friend clicks it, Steam starts the game with this command line
        # (or, if the game is already running, sends GameLobbyJoinRequested_t).
        friends = self.sw.SteamFriends()
        friends.SetRichPresence("connect", f"+connect_lobby {self.lobby_id}")
        friends.SetRichPresence("status", "Hosting a Pong lobby")
        self.status = "Waiting for an opponent... (friends can Join Game, or press I)"

    def invite_friend(self) -> None:
        """Open the Steam overlay's invite dialog (needs the overlay to work, see README)."""
        if self.lobby_id:
            self.sw.SteamFriends().ActivateGameOverlayInviteDialog(self.sw.CSteamID(self.lobby_id))

    def search(self) -> None:
        sw = self.sw
        self.found = []
        self.status = "Searching..."
        # Filters must be set before every search. Only lobbies carrying our tag.
        self.matchmaking.AddRequestLobbyListStringFilter(
            LOBBY_KEY, "1", sw.ELobbyComparison.k_ELobbyComparisonEqual)
        self.matchmaking.AddRequestLobbyListDistanceFilter(
            sw.ELobbyDistanceFilter.k_ELobbyDistanceFilterWorldwide)
        self._listed.Set(self.matchmaking.RequestLobbyList(), self._on_list)

    def _on_list(self, p, io_failure: bool) -> None:
        if io_failure or p is None:
            self.status = "Search failed."
            return
        for i in range(min(p.m_nLobbiesMatching, 9)):
            lobby = self.matchmaking.GetLobbyByIndex(i)
            name = self.matchmaking.GetLobbyData(lobby, "host") or "?"
            self.found.append((lobby.ConvertToUint64(), name))
        self.status = (f"{len(self.found)} lobby(ies). Press a number to join."
                       if self.found else "No lobbies found. Host one on another account (H).")

    def join(self, lobby_id: int) -> None:
        self.status = "Joining..."
        self._joined.Set(self.matchmaking.JoinLobby(self.sw.CSteamID(lobby_id)), self._on_joined)

    def _on_joined(self, p, io_failure: bool) -> None:
        ok = self.sw.EChatRoomEnterResponse.k_EChatRoomEnterResponseSuccess
        if io_failure or p is None or p.m_EChatRoomEnterResponse != ok:
            self.status = "Could not join that lobby."
            return
        self.lobby_id, self.is_host = p.m_ulSteamIDLobby, False
        self.sw.SteamFriends().SetRichPresence("status", "Playing Pong")
        self.refresh_opponent()

    def refresh_opponent(self) -> None:
        """Find the other member of the lobby (the lobby has at most two)."""
        self.opponent = 0
        if not self.lobby_id:
            return
        lobby = self.sw.CSteamID(self.lobby_id)
        for i in range(self.matchmaking.GetNumLobbyMembers(lobby)):
            member = self.matchmaking.GetLobbyMemberByIndex(lobby, i).ConvertToUint64()
            if member != self.me:
                self.opponent = member

    def leave(self) -> None:
        if self.lobby_id:
            self.matchmaking.LeaveLobby(self.sw.CSteamID(self.lobby_id))
        if self.opponent:
            self.messages.CloseSessionWithUser(self._identity(self.opponent))
        self.lobby_id, self.is_host, self.opponent = 0, False, 0
        self.sw.SteamFriends().ClearRichPresence()   # no more "Join Game"

    # -- messages ------------------------------------------------------------------------
    def _identity(self, steam_id: int):
        ident = self.sw.SteamNetworkingIdentity()
        ident.SetSteamID64(steam_id)
        return ident

    def _on_session_request(self, p) -> None:
        if p.m_identityRemote.GetSteamID64() == self.opponent:
            self.messages.AcceptSessionWithUser(p.m_identityRemote)

    def send(self, data: bytes) -> None:
        # Unreliable = fast, may be dropped. Fine here: a newer packet follows in 1/60 s.
        # AutoRestartBrokenSession reconnects by itself if the link dropped.
        flags = (self.sw.k_nSteamNetworkingSend_Unreliable
                 | self.sw.k_nSteamNetworkingSend_AutoRestartBrokenSession)
        self.messages.SendMessageToUser(self._identity(self.opponent), data, flags, CHANNEL)

    def receive(self) -> list[bytes]:
        return [m.GetData() for m in self.messages.ReceiveMessagesOnChannel(CHANNEL, 32)]


# --- The program ---------------------------------------------------------------------------

def read_keys(keys) -> int:
    return (keys[pygame.K_s] or keys[pygame.K_DOWN]) - (keys[pygame.K_w] or keys[pygame.K_UP])


def main() -> int:
    args = sys.argv[1:]
    max_frames = int(args[args.index("--frames") + 1]) if "--frames" in args else 0
    sw = None if ("--practice" in args or max_frames) else init_steam()
    if sw:
        sw.SteamAPI_RunCallbacks()

    pygame.init()
    screen = pygame.display.set_mode((W, H))
    pygame.display.set_caption("Steam Pong")
    font, small = pygame.font.Font(None, 48), pygame.font.Font(None, 28)
    clock = pygame.time.Clock()

    lobby = Lobby(sw) if sw else None
    # Started from a friend's "Join Game"? Steam passes "+connect_lobby <id>".
    if lobby and "+connect_lobby" in args:
        lobby.join(int(args[args.index("+connect_lobby") + 1]))
    game = Pong()
    mode = "practice" if (max_frames or "--practice" in args) else "menu"
    # modes: menu, browse (lobby list), waiting (hosting), play (online), practice (vs bot)
    notice = "" if sw or mode != "menu" else "Steam not running: only practice (P) works."
    last_guest_input = 0
    frame = 0
    try:
        running = True
        while running:
            dt = 1 / 60
            frame += 1
            if max_frames and frame > max_frames:
                break

            # --- input ---------------------------------------------------------------
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN:
                    key = event.key
                    if key == pygame.K_ESCAPE:
                        if mode in ("menu",):
                            running = False
                        else:
                            if lobby:
                                lobby.leave()
                            mode, game, notice = "menu", Pong(), ""
                    elif mode == "menu":
                        if key == pygame.K_p:
                            mode, game = "practice", Pong()
                        elif key == pygame.K_h and lobby:
                            lobby.host()
                            mode = "waiting"
                        elif key == pygame.K_j and lobby:
                            lobby.search()
                            mode = "browse"
                    elif mode == "browse" and pygame.K_1 <= key <= pygame.K_9:
                        index = key - pygame.K_1
                        if index < len(lobby.found):
                            lobby.join(lobby.found[index][0])
                    elif mode == "browse" and key == pygame.K_r:
                        lobby.search()
                    elif mode == "waiting" and key == pygame.K_i:
                        lobby.invite_friend()

            # --- Steam: run callbacks once per frame --------------------------------------
            if sw:
                sw.SteamAPI_RunCallbacks()

            # --- state transitions driven by the lobby --------------------------------------
            if lobby and mode == "menu" and lobby.lobby_id:
                mode = "waiting"      # joined through a friend (invite or Join Game)
            if lobby and mode in ("waiting", "browse") and lobby.lobby_id:
                lobby.refresh_opponent()
                if lobby.opponent:            # both players are in: start the match
                    mode, game, last_guest_input = "play", Pong(), 0
                else:                         # we are in a lobby alone: wait for someone
                    mode = "waiting"
            if lobby and mode == "play" and not lobby.opponent:
                # The other player left. Host goes back to waiting; guest goes to the menu.
                if lobby.is_host:
                    mode, notice = "waiting", "Opponent left."
                else:
                    lobby.leave()
                    mode, notice = "menu", "The host left."

            # --- game logic -----------------------------------------------------------------
            my_dir = read_keys(pygame.key.get_pressed())
            if mode == "practice":
                left = bot_direction(game.left_y, game.ball_y) if max_frames else my_dir
                game.step(dt, left, bot_direction(game.right_y, game.ball_y))
            elif mode == "play" and lobby.is_host:
                for data in lobby.receive():      # guest's key presses
                    if data[:1] == b"I" and len(data) == INPUT.size:
                        last_guest_input = max(-1, min(1, INPUT.unpack(data)[1]))
                game.step(dt, my_dir, last_guest_input)
                lobby.send(game.pack())           # tell the guest what the world looks like
            elif mode == "play":
                lobby.send(INPUT.pack(b"I", my_dir))   # tell the host what we pressed
                for data in lobby.receive():
                    if data[:1] == b"S" and len(data) == STATE.size:
                        game.unpack(data)

            # --- drawing --------------------------------------------------------------------
            screen.fill((16, 18, 30))
            if mode in ("practice", "play"):
                pygame.draw.rect(screen, (230, 230, 230), (20, game.left_y, PADDLE_W, PADDLE_H))
                pygame.draw.rect(screen, (230, 230, 230),
                                 (W - 20 - PADDLE_W, game.right_y, PADDLE_W, PADDLE_H))
                pygame.draw.rect(screen, (240, 200, 80),
                                 (game.ball_x, game.ball_y, BALL_SIZE, BALL_SIZE))
                screen.blit(font.render(f"{game.score[0]}   {game.score[1]}", True, (230, 230, 230)),
                            (W // 2 - 40, 10))
                if mode == "play":
                    side = "left" if lobby.is_host else "right"
                    screen.blit(small.render(f"You are the {side} paddle. Esc: leave.",
                                             True, (140, 140, 160)), (10, H - 28))
                if game.winner is not None:
                    won = (game.winner == 0) == (mode == "practice" or lobby.is_host)
                    screen.blit(font.render("You win!" if won else "You lose",
                                            True, (120, 255, 120)), (W // 2 - 70, H // 2))
            else:
                lines = {
                    "menu": ["STEAM PONG", "", "H  host a lobby", "J  find a lobby",
                             "P  practice vs bot", "Esc  quit", "", notice],
                    "waiting": ["Hosting", "", lobby.status if lobby else "", notice, "",
                                "Esc  cancel"],
                    "browse": ["Lobbies", ""]
                    + [f"{i + 1}  {name}'s game" for i, (_, name) in enumerate(lobby.found)]
                    + ["", lobby.status, "R refresh   Esc back"] if lobby else [],
                }[mode]
                for i, text in enumerate(lines):
                    screen.blit((font if i == 0 else small).render(text, True, (230, 230, 230)),
                                (40, 40 + i * 34))
            pygame.display.flip()
            clock.tick(60)
    finally:
        if lobby:
            lobby.leave()
        pygame.quit()
        if sw:
            sw.SteamAPI_Shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
