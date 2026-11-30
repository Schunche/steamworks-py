"""Click the Target: a tiny pygame-ce game wired to Steam.

Shows the persona name, pumps Steam callbacks every frame, unlocks Spacewar's
ACH_WIN_ONE_GAME when you win, and shuts Steam down cleanly. Without Steam it
still runs (offline mode).

Run:  python game.py        (Steam running and logged in, app ID 480)
Test: python game.py --frames 300   (plays itself by clicking the target, then quits)
"""

import random
import sys
from pathlib import Path

import pygame

import steamworks as sw

APP_ID = 480  # Spacewar. Replace with your own app ID when you ship.
ACHIEVEMENT = "ACH_WIN_ONE_GAME"
HITS_TO_WIN = 10
SIZE = (640, 480)


def base_dir() -> Path:
    # Next to the exe when frozen by PyInstaller, next to this file otherwise.
    return Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent


def init_steam() -> str | None:
    """Return the persona name, or None if Steam isn't available."""
    # In development steam_appid.txt makes Steam use app 480. Shipped builds
    # must NOT contain this file; they use RestartAppIfNecessary instead.
    appid_file = Path.cwd() / "steam_appid.txt"
    if not getattr(sys, "frozen", False) and not appid_file.exists():
        appid_file.write_text(f"{APP_ID}\n")
    if getattr(sys, "frozen", False) and sw.SteamAPI_RestartAppIfNecessary(APP_ID):
        sys.exit(0)  # Steam is relaunching the game
    result, error = sw.SteamAPI_InitEx()
    if result != sw.ESteamAPIInitResult.k_ESteamAPIInitResult_OK:
        print(f"Steam unavailable, playing offline: {error}", file=sys.stderr)
        return None
    return sw.SteamFriends().GetPersonaName()


def unlock_achievement() -> str:
    stats = sw.SteamUserStats()
    if stats is None:
        return "Steam offline: no achievement"
    stats.SetAchievement(ACHIEVEMENT)
    stats.StoreStats()
    return "Achievement unlocked!"


def main() -> int:
    max_frames = int(sys.argv[sys.argv.index("--frames") + 1]) if "--frames" in sys.argv else 0
    persona = init_steam()
    pygame.init()
    screen = pygame.display.set_mode(SIZE)
    pygame.display.set_caption("Click the Target")
    font = pygame.font.Font(None, 36)
    clock = pygame.time.Clock()

    hits, radius = 0, 30
    pos = (SIZE[0] // 2, SIZE[1] // 2)
    message = ""
    won = False
    frame = 0
    try:
        running = True
        while running:
            if max_frames:  # test mode: click the target every frame, quit after max_frames
                pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1))
                frame += 1
                if frame > max_frames:
                    running = False
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.MOUSEBUTTONDOWN and not won:
                    dx, dy = event.pos[0] - pos[0], event.pos[1] - pos[1]
                    if dx * dx + dy * dy <= radius * radius:
                        hits += 1
                        pos = (random.randint(radius, SIZE[0] - radius),
                               random.randint(60 + radius, SIZE[1] - radius))
                        if hits >= HITS_TO_WIN:
                            won = True
                            message = unlock_achievement()

            sw.SteamAPI_RunCallbacks()  # once per frame

            screen.fill((20, 24, 40))
            who = persona if persona else "offline"
            screen.blit(font.render(f"Player: {who}   Hits: {hits}/{HITS_TO_WIN}",
                                    True, (230, 230, 230)), (10, 10))
            if won:
                screen.blit(font.render(f"You win! {message}", True, (120, 255, 120)),
                            (10, SIZE[1] // 2))
            else:
                pygame.draw.circle(screen, (230, 70, 70), pos, radius)
            pygame.display.flip()
            clock.tick(60)
    finally:
        pygame.quit()
        sw.SteamAPI_Shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
