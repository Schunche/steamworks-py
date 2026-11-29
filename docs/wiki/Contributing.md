# Contributing and CI

## Branches

Work happens on `dev` (push straight to it). `master` stays stable and receives merges from `dev` when released.

## Local development

```sh
python3.15 -m venv .venv
.venv/bin/pip install ".[test]"      # needs the SDK, see Installation
.venv/bin/python -I -m pytest tests
```

The build writes `codegen_report.txt` (in the CMake build directory, `build/<wheel tag>/generated/`). It lists every method the generator could not bind and why, the hand-written wrappers (`codegen/config.py` `HAND_WRITTEN`) and the methods that are unsupported by design (`UNSUPPORTED`).

## CI

`.github/workflows/ci.yml` has two jobs:

- **unit** needs no SDK. It checks syntax and runs the SDK-discovery tests, which use tiny fake SDK layouts.
- **build** compiles the extension and runs the tests on Linux x64/arm64, Windows x64/x86 and macOS arm64/x64. We never keep Valve's SDK in the repository, so the job downloads it from a place you control. Add two repository secrets:
  - `STEAMWORKS_SDK_URL`: a direct download URL of `steamworks_sdk_165.zip` (for example private storage).
  - `STEAMWORKS_SDK_SHA256`: its SHA-256 (optional, recommended).

  Without `STEAMWORKS_SDK_URL` (for example pull requests from forks) the build job is skipped with a notice. The job does not upload wheels, because a build contains Valve's `steam_api` binary.
