"""Python bindings for the Steamworks SDK, mirroring the C++ API 1:1.

    import steamworks
    ok, msg = steamworks.SteamAPI_InitEx()
    print(steamworks.SteamUser().GetSteamID())
"""

from __future__ import annotations

import os as _os
import sys as _sys

if _sys.platform == "win32":  # steam_api64.dll lives next to the extension
    _os.add_dll_directory(_os.path.dirname(__file__))

from ._steamworks import *  # noqa: E402,F401,F403
from ._steamworks import STEAMWORKS_SDK_VERSION as STEAMWORKS_SDK_VERSION  # noqa: E402
from ._matchmaking import (  # noqa: E402
    ISteamMatchmakingPingResponse as ISteamMatchmakingPingResponse,
    ISteamMatchmakingPlayersResponse as ISteamMatchmakingPlayersResponse,
    ISteamMatchmakingRulesResponse as ISteamMatchmakingRulesResponse,
    ISteamMatchmakingServerFriendsResponse as ISteamMatchmakingServerFriendsResponse,
    ISteamMatchmakingServerListResponse as ISteamMatchmakingServerListResponse,
)
from ._callbacks import CCallback as CCallback, CCallResult as CCallResult  # noqa: E402

__version__ = "0.1.0.dev0"
