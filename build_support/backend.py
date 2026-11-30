"""In-tree PEP 517 backend: a thin wrapper around scikit-build-core.

Before handing off to scikit-build-core it
  * locates the user's Steamworks SDK (zip or folder) with clear errors, and
  * checks that a C++ compiler is available, with clear errors,
then passes the resolved SDK path to CMake as STEAMWORKS_SDK_DIR.

Building an sdist does not need the SDK or a compiler.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from scikit_build_core import build as _skb

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sdk_locate  # noqa: E402

PROJECT_DIR = Path(__file__).resolve().parent.parent
COMPILER_SCRIPT_URL = (
    "https://raw.githubusercontent.com/Schunche/steamworks-py/dev/scripts/install_compiler.py"
)

# sdist hooks need neither SDK nor compiler.
get_requires_for_build_sdist = _skb.get_requires_for_build_sdist
build_sdist = _skb.build_sdist


def _quiet() -> bool:
    return os.environ.get("STEAMWORKS_QUIET", "").lower() not in ("", "0", "false", "no")


def _fail(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)
    raise SystemExit(1)


def _have_msvc() -> bool:
    if shutil.which("cl"):
        return True
    pf = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    vswhere = Path(pf) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
    if not vswhere.is_file():
        return False
    try:
        out = subprocess.run(
            [str(vswhere), "-latest", "-products", "*", "-requires",
             "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"],
            capture_output=True, text=True, timeout=30,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return False
    return bool(out)


def _check_compiler() -> None:
    cxx = os.environ.get("CXX") or os.environ.get("CMAKE_CXX_COMPILER")
    if cxx:
        return  # user chose one explicitly; let CMake report problems
    if os.name == "nt":
        ok = _have_msvc() or shutil.which("clang-cl") or shutil.which("g++")
        manual = (
            'winget install Microsoft.VisualStudio.2022.BuildTools --override '
            '"--add Microsoft.VisualStudio.Workload.VCTools '
            '--add Microsoft.VisualStudio.Component.VC.Tools.x86.x64 '
            '--add Microsoft.VisualStudio.Component.Windows11SDK.26100 --passive --norestart"'
        )
    else:
        ok = any(shutil.which(c) for c in ("c++", "g++", "clang++"))
        if sys.platform == "darwin":
            manual = "xcode-select --install"
        else:
            manual = "sudo apt install g++   (Debian/Ubuntu)\n    sudo dnf install gcc-c++   (Fedora)"
    if ok:
        return
    _fail(sdk_locate._banner(
        "no C++ compiler found",
        f"""
steamworks-py compiles a small native module against your Steamworks SDK at
install time, so it needs a C++ compiler.

Install one with:
    {manual}

Or let our helper script do it (it asks before changing anything):
    python install_compiler.py
  (download: {COMPILER_SCRIPT_URL})

Then run pip install again.
""",
    ))


def _prepare(config_settings: dict | None) -> dict:
    try:
        root, version = sdk_locate.resolve(PROJECT_DIR, log=lambda m: None if _quiet() else print(m, file=sys.stderr))
    except sdk_locate.SdkError as e:
        _fail(str(e))
    _check_compiler()
    cs = dict(config_settings or {})
    cs["cmake.define.STEAMWORKS_SDK_DIR"] = str(root)
    cs["cmake.define.STEAMWORKS_SDK_VERSION"] = version
    return cs


def get_requires_for_build_wheel(config_settings=None):
    return _skb.get_requires_for_build_wheel(config_settings)


def prepare_metadata_for_build_wheel(metadata_directory, config_settings=None):
    return _skb.prepare_metadata_for_build_wheel(metadata_directory, config_settings)


def build_wheel(wheel_directory, config_settings=None, metadata_directory=None):
    return _skb.build_wheel(wheel_directory, _prepare(config_settings), metadata_directory)


def get_requires_for_build_editable(config_settings=None):
    return _skb.get_requires_for_build_editable(config_settings)


def prepare_metadata_for_build_editable(metadata_directory, config_settings=None):
    return _skb.prepare_metadata_for_build_editable(metadata_directory, config_settings)


def build_editable(wheel_directory, config_settings=None, metadata_directory=None):
    return _skb.build_editable(wheel_directory, _prepare(config_settings), metadata_directory)
