#!/usr/bin/env python3
"""Install a C++ compiler so `pip install steamworks-bindings` can build the extension.

Usage:
    python install_compiler.py            # asks before changing anything
    python install_compiler.py --yes      # no prompt
    python install_compiler.py --dry-run  # only print what would run

Needs no packages beyond the standard library. It prints every command before running it.
Supported: Windows (winget + Visual Studio Build Tools), macOS (Xcode Command Line Tools) and
Linux (apt, dnf, yum, pacman, zypper, apk).
"""

from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
import sys


def have_compiler() -> bool:
    if os.environ.get("CXX") and shutil.which(os.environ["CXX"].split()[0]):
        return True
    if sys.platform == "win32":
        if shutil.which("cl") or shutil.which("clang-cl") or shutil.which("g++"):
            return True
        pf = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
        vswhere = os.path.join(pf, "Microsoft Visual Studio", "Installer", "vswhere.exe")
        if os.path.isfile(vswhere):
            out = subprocess.run(
                [vswhere, "-latest", "-products", "*", "-requires",
                 "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"],
                capture_output=True, text=True,
            ).stdout.strip()
            return bool(out)
        return False
    return any(shutil.which(c) for c in ("c++", "g++", "clang++"))


def linux_commands() -> list[list[str]] | None:
    sudo = [] if hasattr(os, "geteuid") and os.geteuid() == 0 else ["sudo"]
    table = [
        ("apt-get", [sudo + ["apt-get", "update"], sudo + ["apt-get", "install", "-y", "g++", "make"]]),
        ("dnf", [sudo + ["dnf", "install", "-y", "gcc-c++", "make"]]),
        ("yum", [sudo + ["yum", "install", "-y", "gcc-c++", "make"]]),
        ("pacman", [sudo + ["pacman", "-S", "--needed", "--noconfirm", "gcc", "make"]]),
        ("zypper", [sudo + ["zypper", "--non-interactive", "install", "gcc-c++", "make"]]),
        ("apk", [sudo + ["apk", "add", "g++", "make", "musl-dev"]]),
    ]
    for exe, cmds in table:
        if shutil.which(exe):
            return cmds
    return None


def commands() -> list[list[str]] | None:
    if sys.platform == "win32":
        if not shutil.which("winget"):
            return None
        return [[
            "winget", "install", "--id", "Microsoft.VisualStudio.2022.BuildTools", "-e",
            "--accept-package-agreements", "--accept-source-agreements",
            "--override",
            # Only the workload's required parts (MSBuild etc.), the compiler and one Windows
            # SDK. --includeRecommended would add much more that the build does not use.
            "--add Microsoft.VisualStudio.Workload.VCTools "
            "--add Microsoft.VisualStudio.Component.VC.Tools.x86.x64 "
            "--add Microsoft.VisualStudio.Component.Windows11SDK.26100 "
            "--passive --norestart",
        ]]
    if sys.platform == "darwin":
        return [["xcode-select", "--install"]]
    return linux_commands()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-y", "--yes", action="store_true", help="do not ask for confirmation")
    ap.add_argument("--dry-run", action="store_true", help="print the commands without running them")
    args = ap.parse_args()

    if have_compiler():
        print("A C++ compiler is already installed. Nothing to do.")
        return 0

    cmds = commands()
    if cmds is None:
        print(f"Could not detect how to install a compiler on {platform.system()}.\n"
              "Install a C++17 compiler manually (g++ / clang++ / Visual Studio Build Tools) and re-run pip.")
        return 1

    print("This will run:")
    for c in cmds:
        print("   ", " ".join(f'"{x}"' if " " in x else x for x in c))
    if args.dry_run:
        return 0
    if not args.yes:
        try:
            if input("Continue? [y/N] ").strip().lower() not in ("y", "yes"):
                print("Cancelled.")
                return 1
        except EOFError:
            print("Cancelled (no terminal for the prompt; use --yes).")
            return 1

    for c in cmds:
        rc = subprocess.call(c)
        if rc != 0:
            print(f"Command failed with exit code {rc}.")
            return rc
    if sys.platform == "win32":
        print("\nDone. Open a new terminal before running pip so the new tools are found.")
    elif sys.platform == "darwin":
        print("\nFinish the installer dialog that appeared, then run pip again.")
    else:
        print("\nDone. Run pip install again.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
