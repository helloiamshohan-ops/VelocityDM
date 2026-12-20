# PyInstaller spec — build on Windows:  pyinstaller packaging/VelocityDM.spec
import sys
from pathlib import Path

root = Path(SPECPATH).parent

a = Analysis(
    [str(root / "run.py")],
    pathex=[str(root)],
    binaries=[],
    datas=[(str(root / "assets"), "assets"),
           (str(root / "browser-extension"), "browser-extension"),
           (str(root / "velocitydm" / "qml"), "velocitydm/qml")],
    hiddenimports=["yt_dlp"],
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="VelocityDM",
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(root / "assets" / "icon.ico"),
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="VelocityDM")
