# steamworks-py

Python bindings **generator** for the Steamworks SDK. Status: planning; no implementation yet.

- PyPI name: `steamworks-py`. Import name: `steamworks`.
- License: Apache-2.0 (see `LICENSE`, `NOTICE` credits Schunche).

## Core idea

Turn a user-supplied Steamworks SDK (latest from partner.steamgames.com; currently v1.65)
into a compiled Python module. **We never ship the SDK, its headers, or its binaries.**
Never commit SDK files to this repo.

## Plan

- **Source of truth:** generate from `sdk/public/steam/steam_api.json`
  (v1.65: 34 interfaces, 921 methods, 196 callbacks).
- **Extension:** compiled for speed. Toolchain: nanobind + scikit-build-core (decided).
  Compile against the user's real SDK headers so struct packing is correct per platform.
- **Install is pip-native:** `STEAMWORKS_SDK=/path/to/sdk pip install steamworks-py`
  builds at install time. Error messages must be very clear (missing SDK path, wrong
  layout, no compiler, etc.). Provide an optional script that installs a C++ compiler
  for users who want it. Goal: as user-friendly as possible.
- **SDK discovery (decided, no auto-download):** we never download the SDK ourselves (partner login required; Valve's terms).
  1. `STEAMWORKS_SDK` accepts either the SDK zip directly or an extracted folder.
  2. If unset, auto-detect `steamworks_sdk_*.zip` files and extracted SDK folders in common locations (project dir, `~/Downloads`); newest SDK version wins.
  3. If nothing is found, fail with a guided error: the partner download link (https://partner.steamgames.com/downloads/list) and the exact next command to run.
- **Python:** >= 3.15.
- **SDK version:** target the latest SDK only.
- **Platforms:** desktop first: Windows 32/64, Linux 32/64/arm64, macOS. Android later.
- **Testing:** use app ID 480 (Spacewar).

## API design rules

- Exact 1:1 mirror of the C++ API names. Minimize changes; the goal is none.
- Overloads that the flat API splits (e.g. `GetStatInt32` / `GetStatFloat`) are
  re-merged into one method dispatching on argument type (e.g. `GetStat`).
- Matchmaking `*Response` interfaces need a C++ shim.
- `CSteamID` / `CGameID` are handled by hand.
- Normal synchronous callbacks and call results; **no asyncio**.
- Ship generated `.pyi` stubs.

## Roadmap

Module by module, goal is the full API:
1. Core init + `ISteamUser`
2. `ISteamUserStats`
3. Remaining interfaces
