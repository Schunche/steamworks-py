# Installation

steamworks-py does **not** ship the SDK. `pip install` compiles the extension on your machine against the SDK you downloaded, so struct layouts match your platform.

## Requirements

1. **Python 3.15 or newer.**
2. **A C++ compiler**: Visual Studio Build Tools (MSVC) on Windows, `g++`/`clang++` on Linux, Xcode command line tools on macOS. CMake is pulled in automatically by the build.
3. **The Steamworks SDK** (latest, currently 1.65). Download the zip `steamworks_sdk_165.zip` from <https://partner.steamgames.com/downloads/list>. A free Steamworks partner account is required (Valve's terms; we cannot download it for you).

## Install

Put the SDK zip in your current directory or `~/Downloads` and run:

```sh
pip install steamworks-bindings
```

The installer auto-detects `steamworks_sdk_*.zip` files and extracted SDK folders in common places (project directory, `~/Downloads`) and uses the **newest version** it finds. If several SDKs are found, the build log prints a note listing the others it ignored.

To point it somewhere else, set `STEAMWORKS_SDK` to either the **zip** or the **extracted folder**:

```sh
# Linux / macOS
STEAMWORKS_SDK=/path/to/steamworks_sdk_165.zip pip install steamworks-bindings

# Windows (PowerShell)
$env:STEAMWORKS_SDK = "C:\path\to\steamworks_sdk_165.zip"; pip install steamworks-bindings
```

`STEAMWORKS_SDK` always overrides auto-detection, so use it to pick an older SDK or one outside the searched locations.

## Rebuilding against a new SDK

Running `pip install steamworks-bindings` again does **not** rebuild: pip sees the package is already installed (or reuses its cached wheel). To rebuild against a new SDK, force it:

```sh
pip install --force-reinstall --no-cache-dir steamworks-bindings
# or with uv
uv pip install --reinstall --no-cache steamworks-bindings
```

## Guided errors

If something is missing, the build stops with a message that says what is wrong and the exact next command:

- **SDK not found**: lists where it looked, the download link, and the command to run.
- **`STEAMWORKS_SDK` path does not exist** or **does not look like an SDK**: tells you what layout it expects (the zip, or the `sdk` folder containing `public/steam/steam_api.json`).
- **Incomplete SDK folder**: lists the missing files; re-download the SDK.
- **No C++ compiler found**: tells you what to install for your OS.

## Installing a compiler for you

If you have no compiler, `scripts/install_compiler.py` installs one (on Windows, via winget, only the Visual Studio Build Tools parts the build needs: MSVC, MSBuild and a Windows SDK, not the Visual Studio IDE; Xcode command line tools on macOS, `g++` through your package manager on Linux). It prints every command and asks before running it:

```sh
python scripts/install_compiler.py            # asks first
python scripts/install_compiler.py --dry-run  # only show what it would run
```

An optional helper script, `scripts/install_compiler.py`, installs a compiler for you (it asks first).

## Verify

```python
import steamworks
print(steamworks.STEAMWORKS_SDK_VERSION)
```

## Editor setup

The build ships `.pyi` type stubs. See [Troubleshooting](Troubleshooting#pylance--pyright-shows-unknown-import-symbol) if Pylance doesn't pick them up.
