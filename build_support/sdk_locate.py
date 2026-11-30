"""Find, validate and (if needed) extract the user's Steamworks SDK.

Used by the build backend before CMake runs. It never downloads anything:
the SDK requires a Steamworks partner login and Valve's terms, so the user
supplies it.

Resolution order:
  1. ``STEAMWORKS_SDK`` env var: an SDK zip or an extracted SDK folder.
  2. Auto-detect ``steamworks_sdk_*.zip`` files and extracted SDK folders in
     common locations (project dir, current dir, ~/Downloads, ~/Desktop).
     The newest SDK version wins.
  3. Otherwise fail with a guided error.

Run directly to see what would be used:  python build_support/sdk_locate.py
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path

DOWNLOAD_URL = "https://partner.steamgames.com/downloads/list"
ENV_VAR = "STEAMWORKS_SDK"
JSON_REL = "public/steam/steam_api.json"
REQUIRED = (JSON_REL, "public/steam/steam_api.h", "redistributable_bin")
_VERSION_RE = re.compile(rb"^v(\d+)\.(\d+)", re.MULTILINE)
_ZIP_NAME_RE = re.compile(r"steamworks_sdk_?(\d+)", re.IGNORECASE)


class SdkError(Exception):
    """A user-facing error; the message is printed as-is."""


@dataclass
class SdkCandidate:
    path: Path            # zip file or the folder that contains public/ and redistributable_bin/
    version: tuple[int, int]
    is_zip: bool
    inner: str = ""       # for zips: prefix inside the archive ("sdk/" usually)

    @property
    def version_str(self) -> str:
        return f"{self.version[0]}.{self.version[1]:02d}"


# --------------------------------------------------------------------------- helpers

def _banner(title: str, body: str) -> str:
    line = "=" * 78
    return f"\n{line}\nsteamworks-py: {title}\n{line}\n{body.strip()}\n{line}\n"


def _install_cmd(sdk_hint: str) -> str:
    if os.name == "nt":
        return f'set {ENV_VAR}={sdk_hint}\n    pip install steamworks-bindings'
    return f"{ENV_VAR}={sdk_hint} pip install steamworks-bindings"


def _version_from_readme(data: bytes) -> tuple[int, int] | None:
    m = _VERSION_RE.search(data)
    return (int(m.group(1)), int(m.group(2))) if m else None


def _version_from_name(name: str) -> tuple[int, int] | None:
    m = _ZIP_NAME_RE.search(name)
    if not m:
        return None
    digits = m.group(1)  # "165" -> 1.65
    return (int(digits[0]), int(digits[1:] or 0))


def _sdk_root_in_folder(folder: Path) -> Path | None:
    for cand in (folder, folder / "sdk"):
        if (cand / JSON_REL).is_file():
            return cand
    return None


def _inspect_folder(folder: Path) -> SdkCandidate | None:
    root = _sdk_root_in_folder(folder)
    if root is None:
        return None
    ver = None
    readme = root / "Readme.txt"
    if readme.is_file():
        ver = _version_from_readme(readme.read_bytes())
    ver = ver or _version_from_name(folder.name) or (0, 0)
    return SdkCandidate(root, ver, False)


def _inspect_zip(path: Path) -> SdkCandidate | None:
    try:
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
            inner = None
            for n in names:
                if n.endswith(JSON_REL):
                    inner = n[: -len(JSON_REL)]
                    break
            if inner is None:
                return None
            ver = None
            if inner + "Readme.txt" in names:
                ver = _version_from_readme(zf.read(inner + "Readme.txt"))
    except (zipfile.BadZipFile, OSError):
        return None
    ver = ver or _version_from_name(path.name) or (0, 0)
    return SdkCandidate(path, ver, True, inner)


def inspect(path: Path) -> SdkCandidate | None:
    if path.is_file() and path.suffix.lower() == ".zip":
        return _inspect_zip(path)
    if path.is_dir():
        return _inspect_folder(path)
    return None


def search_dirs(project_dir: Path | None = None) -> list[Path]:
    dirs: list[Path] = []
    for d in (project_dir, Path.cwd(), os.environ.get("PWD"), os.environ.get("INIT_CWD")):
        if d:
            dirs.append(Path(d))
    home = Path.home()
    dirs += [home / "Downloads", home / "Desktop"]
    out, seen = [], set()
    for d in dirs:
        try:
            r = d.resolve()
        except OSError:
            continue
        if r not in seen and r.is_dir():
            seen.add(r)
            out.append(r)
    return out


def autodetect(project_dir: Path | None = None) -> list[SdkCandidate]:
    found: list[SdkCandidate] = []
    for d in search_dirs(project_dir):
        entries = []
        try:
            entries = list(d.iterdir())
        except OSError:
            continue
        for e in entries:
            name = e.name.lower()
            if e.is_file() and name.startswith("steamworks_sdk") and name.endswith(".zip"):
                c = _inspect_zip(e)
            elif e.is_dir() and (name.startswith("steamworks_sdk") or name == "sdk"):
                c = _inspect_folder(e)
            else:
                continue
            if c:
                found.append(c)
    # newest version first; at equal version prefer an extracted folder (no unzip)
    found.sort(key=lambda c: (c.version, not c.is_zip), reverse=True)
    return found


def _cache_dir() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Caches"
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    return base / "steamworks-py"


def extract(c: SdkCandidate) -> Path:
    """Extract the parts of an SDK zip we need into a cache dir; return the SDK root."""
    st = c.path.stat()
    key = hashlib.sha256(f"{c.path.resolve()}|{st.st_size}|{st.st_mtime_ns}".encode()).hexdigest()[:12]
    dest = _cache_dir() / f"sdk-{c.version_str}-{key}"
    marker = dest / ".complete"
    if marker.is_file():
        return dest
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    wanted = (c.inner + "public/", c.inner + "redistributable_bin/", c.inner + "Readme.txt")
    with zipfile.ZipFile(c.path) as zf:
        for info in zf.infolist():
            if not info.filename.startswith(wanted) or info.is_dir():
                continue
            rel = Path(info.filename[len(c.inner):])
            if rel.is_absolute() or ".." in rel.parts:
                continue  # never write outside dest
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)
    marker.write_text(str(c.path))
    return dest


def validate(root: Path) -> None:
    missing = [r for r in REQUIRED if not (root / r).exists()]
    if missing:
        raise SdkError(_banner(
            "the Steamworks SDK folder looks incomplete",
            f"""
Folder: {root}
Missing: {', '.join(missing)}

Expected the layout of Valve's SDK zip:
    sdk/public/steam/steam_api.json
    sdk/public/steam/steam_api.h
    sdk/redistributable_bin/...

Point {ENV_VAR} at the SDK zip itself (simplest) or at the extracted 'sdk' folder.
Re-download it from {DOWNLOAD_URL} if files are missing.
""",
        ))


def resolve(project_dir: Path | None = None, *, log=print) -> tuple[Path, str]:
    """Return (sdk_root, version_str). Raises SdkError with a guided message."""
    env = os.environ.get(ENV_VAR, "").strip().strip('"')
    if env:
        p = Path(env).expanduser()
        if not p.exists():
            raise SdkError(_banner(
                f"{ENV_VAR} points to a path that does not exist",
                f"""
{ENV_VAR}={env}

Set it to your downloaded SDK zip (e.g. steamworks_sdk_165.zip) or to the
extracted SDK folder, then run:

    {_install_cmd('/path/to/steamworks_sdk_165.zip')}
""",
            ))
        c = inspect(p)
        if c is None:
            raise SdkError(_banner(
                f"{ENV_VAR} does not look like a Steamworks SDK",
                f"""
{ENV_VAR}={p}

It must be either
  - the SDK zip from Valve (contains sdk/{JSON_REL}), or
  - the extracted SDK folder (the 'sdk' folder, or the folder containing it).

Download the SDK from {DOWNLOAD_URL}
""",
            ))
        source = f"{ENV_VAR}"
    else:
        found = autodetect(project_dir)
        if not found:
            looked = "\n".join(f"    {d}" for d in search_dirs(project_dir))
            raise SdkError(_banner(
                "Steamworks SDK not found",
                f"""
steamworks-py builds against your own copy of the Steamworks SDK
(it is not bundled; Valve requires a free Steamworks account to download it).

1. Download the latest SDK zip (e.g. steamworks_sdk_165.zip) from:
       {DOWNLOAD_URL}
2. Either save it to your Downloads folder and run:
       pip install steamworks-bindings
   or point to it explicitly:
       {_install_cmd('/path/to/steamworks_sdk_165.zip')}

Searched for steamworks_sdk_*.zip and extracted SDK folders in:
{looked}
""",
            ))
        c = found[0]
        source = "auto-detected"
        if len(found) > 1:
            others = ", ".join(f"{o.path.name} (v{o.version_str})" for o in found[1:])
            log(f"steamworks-py: also found {others}; using the newest.")

    log(f"steamworks-py: using Steamworks SDK v{c.version_str} ({source}): {c.path}")
    root = extract(c) if c.is_zip else c.path
    validate(root)
    return root, c.version_str


if __name__ == "__main__":
    try:
        root, ver = resolve(Path(__file__).resolve().parent.parent)
    except SdkError as e:
        print(e, file=sys.stderr)
        sys.exit(1)
    print(root)
