"""SDK discovery tests. They use tiny fake SDK layouts, never real Valve files."""

import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "build_support"))
import sdk_locate  # noqa: E402  # pyright: ignore[reportMissingImports]


def make_sdk_dir(root: Path, version: str = "1.65") -> Path:
    major, minor = version.split(".")
    sdk = root / "sdk"
    (sdk / "public" / "steam").mkdir(parents=True)
    (sdk / "redistributable_bin" / "linux64").mkdir(parents=True)
    (sdk / "public" / "steam" / "steam_api.json").write_text("{}")
    (sdk / "public" / "steam" / "steam_api.h").write_text("// fake")
    (sdk / "redistributable_bin" / "linux64" / "libsteam_api.so").write_bytes(b"\0")
    (sdk / "Readme.txt").write_text(f"====\nv{major}.{minor} 1st January 2030\n- fake\n")
    return sdk


def make_sdk_zip(path: Path, version: str = "1.65") -> Path:
    tmp = path.parent / f"_src_{path.stem}"
    sdk = make_sdk_dir(tmp, version)
    with zipfile.ZipFile(path, "w") as zf:
        for f in sdk.rglob("*"):
            if f.is_file():
                zf.write(f, f"sdk/{f.relative_to(sdk).as_posix()}")
    return path


@pytest.fixture(autouse=True)
def clean_env(monkeypatch, tmp_path):
    monkeypatch.delenv("STEAMWORKS_SDK", raising=False)
    monkeypatch.delenv("INIT_CWD", raising=False)
    monkeypatch.setenv("PWD", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "cache"))
    monkeypatch.chdir(tmp_path)
    (tmp_path / "home" / "Downloads").mkdir(parents=True)


def test_env_zip(monkeypatch, tmp_path):
    z = make_sdk_zip(tmp_path / "steamworks_sdk_165.zip")
    monkeypatch.setenv("STEAMWORKS_SDK", str(z))
    root, ver = sdk_locate.resolve(tmp_path / "proj", log=lambda m: None)
    assert ver == "1.65"
    assert (root / "public" / "steam" / "steam_api.json").is_file()
    assert (root / "redistributable_bin" / "linux64" / "libsteam_api.so").is_file()


def test_env_folder(monkeypatch, tmp_path):
    sdk = make_sdk_dir(tmp_path / "extracted", "1.64")
    monkeypatch.setenv("STEAMWORKS_SDK", str(sdk))
    root, ver = sdk_locate.resolve(None, log=lambda m: None)
    assert root == sdk and ver == "1.64"
    monkeypatch.setenv("STEAMWORKS_SDK", str(sdk.parent))  # folder containing 'sdk'
    root, _ = sdk_locate.resolve(None, log=lambda m: None)
    assert root == sdk


def test_autodetect_downloads_newest_wins(tmp_path):
    dl = tmp_path / "home" / "Downloads"
    make_sdk_zip(dl / "steamworks_sdk_164.zip", "1.64")
    make_sdk_zip(dl / "steamworks_sdk_165.zip", "1.65")
    logs: list[str] = []
    root, ver = sdk_locate.resolve(None, log=logs.append)
    assert ver == "1.65"
    assert any("newest" in m for m in logs)


def test_autodetect_project_dir(tmp_path):
    proj = tmp_path / "proj"
    proj.mkdir()
    make_sdk_zip(proj / "steamworks_sdk_165.zip")
    _, ver = sdk_locate.resolve(proj, log=lambda m: None)
    assert ver == "1.65"


def test_not_found_is_guided(tmp_path):
    with pytest.raises(sdk_locate.SdkError) as e:
        sdk_locate.resolve(tmp_path / "proj", log=lambda m: None)
    msg = str(e.value)
    assert "https://partner.steamgames.com/downloads/list" in msg
    assert "STEAMWORKS_SDK=" in msg or "set STEAMWORKS_SDK" in msg


def test_bad_env_paths(monkeypatch, tmp_path):
    monkeypatch.setenv("STEAMWORKS_SDK", str(tmp_path / "nope"))
    with pytest.raises(sdk_locate.SdkError, match="does not exist"):
        sdk_locate.resolve(None, log=lambda m: None)
    junk = tmp_path / "junk.zip"
    with zipfile.ZipFile(junk, "w") as zf:
        zf.writestr("hello.txt", "x")
    monkeypatch.setenv("STEAMWORKS_SDK", str(junk))
    with pytest.raises(sdk_locate.SdkError, match="does not look like"):
        sdk_locate.resolve(None, log=lambda m: None)


def test_incomplete_sdk_reports_missing(monkeypatch, tmp_path):
    sdk = make_sdk_dir(tmp_path / "x")
    for f in (sdk / "redistributable_bin").rglob("*"):
        if f.is_file():
            f.unlink()
    (sdk / "redistributable_bin" / "linux64").rmdir()
    (sdk / "redistributable_bin").rmdir()
    monkeypatch.setenv("STEAMWORKS_SDK", str(sdk))
    with pytest.raises(sdk_locate.SdkError, match="incomplete"):
        sdk_locate.resolve(None, log=lambda m: None)


def test_zip_extraction_is_safe(monkeypatch, tmp_path):
    z = make_sdk_zip(tmp_path / "steamworks_sdk_165.zip")
    with zipfile.ZipFile(z, "a") as zf:
        zf.writestr("sdk/public/../../evil.txt", "x")
    monkeypatch.setenv("STEAMWORKS_SDK", str(z))
    root, _ = sdk_locate.resolve(None, log=lambda m: None)
    assert not (root.parent / "evil.txt").exists() and not (tmp_path / "evil.txt").exists()
