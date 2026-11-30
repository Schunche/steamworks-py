# PyInstaller spec for the example game.  Build:  pyinstaller game.spec
# Bundles the compiled steamworks module AND Valve's steam_api library
# (steam_api64.dll / libsteam_api.so / libsteam_api.dylib), which the build
# installs inside the steamworks package folder.
import glob
import os

import steamworks

pkg = os.path.dirname(steamworks.__file__)
binaries = [(p, "steamworks")
            for pat in ("steam_api*.dll", "libsteam_api*.so", "libsteam_api*.dylib",
                        "_steamworks*.pyd", "_steamworks*.so")
            for p in glob.glob(os.path.join(pkg, pat))]

a = Analysis(
    ["game.py"],
    binaries=binaries,
    hiddenimports=["steamworks", "steamworks._steamworks"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="ClickTheTarget", console=False)
coll = COLLECT(exe, a.binaries, a.datas, name="ClickTheTarget")
