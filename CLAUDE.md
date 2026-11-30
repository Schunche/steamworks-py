# steamworks-py

Python bindings **generator** for the Steamworks SDK. Status: core + `ISteamUser` working (pre-alpha).

- PyPI name: `steamworks-bindings` (`steamworks-py` was rejected as too similar to `steamworkspy`); GitHub repo stays `steamworks-py`. Import name: `steamworks`.
- License: Apache-2.0 (see `LICENSE`, `NOTICE` credits Schunche).

## Branches

`dev` is the working branch: commit and push straight to `dev` (no task branches, no PRs; decided because
branches can't be deleted from the cloud sessions). `master` stays stable and only gets merges from `dev`
when Schun asks.

## Core idea

Turn a user-supplied Steamworks SDK (latest from partner.steamgames.com; currently v1.65)
into a compiled Python module. **We never ship the SDK, its headers, or its binaries.**
Never commit SDK files to this repo.

## Plan

- **Source of truth:** generate from `sdk/public/steam/steam_api.json`
  (v1.65: 34 interfaces, 921 methods, 196 callbacks).
- **Extension:** compiled for speed. Toolchain: nanobind + scikit-build-core (decided).
  Compile against the user's real SDK headers so struct packing is correct per platform.
- **Install is pip-native:** `STEAMWORKS_SDK=/path/to/sdk pip install steamworks-bindings`
  builds at install time. Error messages must be very clear (missing SDK path, wrong
  layout, no compiler, etc.). Provide an optional script that installs a C++ compiler
  for users who want it. Goal: as user-friendly as possible.
- **SDK discovery (decided, no auto-download):** we never download the SDK ourselves (partner login required; Valve's terms).
  1. `STEAMWORKS_SDK` accepts either the SDK zip directly or an extracted folder.
  2. If unset, auto-detect `steamworks_sdk_*.zip` files and extracted SDK folders in common locations (project dir, `~/Downloads`); newest SDK version wins.
  3. If nothing is found, fail with a guided error: the partner download link (https://partner.steamgames.com/downloads/list) and the exact next command to run.
- **Cloud dev sessions:** the SDK zip is kept in the project's shared files at
  `/mnt/project-files/sdk/` (use the newest zip there; build with
  `STEAMWORKS_SDK=/mnt/project-files/sdk/steamworks_sdk_165.zip pip install .`). Never from git.
- **Python:** >= 3.15.
- **SDK version:** target the latest SDK only.
- **Platforms:** desktop first: Windows 32/64, Linux 32/64/arm64, macOS. Android later.
- **Testing:** use app ID 480 (Spacewar).
- **CI:** `.github/workflows/ci.yml` runs unit tests without the SDK; the multi-platform build job skips cleanly (no failure) while the `STEAMWORKS_SDK_URL` repo secret is absent. Adding that secret (and optionally `STEAMWORKS_SDK_SHA256`) turns the build/test matrix on. For 0.1.0 only Linux x64 is tested.

## API design rules

- Exact 1:1 mirror of the C++ API names. Minimize changes; the goal is none.
- Overloads that the flat API splits (e.g. `GetStatInt32` / `GetStatFloat`) are
  re-merged into one method dispatching on argument type (e.g. `GetStat`).
- Out-parameter overloads that differ only in output type (decided): one method with a trailing
  `type=int` (or `type=float`, or a ctypes type such as `ctypes.c_int32` / `ctypes.c_float`) argument, returning `(ok, value)`, e.g. `ok, v = GetStat(name, type=int)`.
  Only the `type=` selector accepts ctypes; there is no ctypes out-parameter form (decided).
  The generator merges these automatically. Use the same convention for future cases.
- Matchmaking `*Response` interfaces need a C++ shim.
- `CSteamID` / `CGameID` are handled by hand.
- Normal synchronous callbacks and call results; **no asyncio**.
- Ship generated `.pyi` stubs.
- Docstrings (methods, interfaces, structs, callbacks, enums, fields) are extracted at build time from the comments in the
  user's own SDK headers (`codegen/docs.py`) and appear in hovers and the stubs. We never ship Valve's text.

## Roadmap

Module by module, goal is the full API:
1. Core init + `ISteamUser` (done)
2. `ISteamUserStats` (done)
3. Remaining interfaces: all bound (incl. game server) except `ISteamClient`. Hand-written wrappers live in `src/cpp/extras.cpp`, `hooks.cpp` and `matchmaking.cpp`; `config.HAND_WRITTEN` and `config.UNSUPPORTED` (types missing from the public SDK) are reported in `codegen_report.txt`

## Layout

- `build_support/` : PEP 517 backend wrapper (SDK discovery/extraction, compiler check, guided errors).
- `codegen/` : `steam_api.json` -> nanobind C++. `config.py` lists bound interfaces (`INTERFACES`),
  overrides and exclusions. The build writes `codegen_report.txt` listing anything skipped.
- `src/cpp/` : hand-written core (`SteamAPI_*`, `CSteamID`, `CGameID`, callback pump). Generated code is
  never committed.
- `src/steamworks/` : Python package; `CCallback` / `CCallResult` (sync, run inside `SteamAPI_RunCallbacks`).
- Dev: `python3.15 -m venv v && v/bin/pip install . pytest && v/bin/python -I -m pytest tests`.

## Generator safety rules

Pointer params are never guessed: a non-const pointer next to a count/size param must be classified by the
JSON annotation (`out_array_count`, `array_count`, ...) or `config.OVERRIDES` (`in_array`, `out_array[:expr]`),
otherwise the method is skipped and reported. Never bind an array pointer as a single element.
