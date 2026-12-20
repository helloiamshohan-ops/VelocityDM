# Building Velocity Download Manager

Developed by Shohan Khan · helloiamshohan@gmail.com

## Requirements

- Python 3.12 (CI pins 3.12.10)
- Dependencies pinned in `requirements.txt` (`PySide6`, `yt-dlp`)
- Windows build additionally: PyInstaller 6.17.0, Inno Setup 6.7.0

## Run from source (any OS)

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt   # Windows: .venv\Scripts\pip
.venv/bin/python run.py                     # Widgets UI (default)
.venv/bin/python run.py --qml               # Qt Quick/QML frontend
```

Data (history/settings/token) lives in `~/.velocitydm/`.

## Tests

```bash
python tests/test_engine.py        # segmented download, pause/resume, store
python tests/test_regressions.py   # rate limiter, ETag/range, scheme allowlist
python tests/test_qml.py           # QML frontend loads (offscreen)
python tests/test_gui.py           # Widgets UI smoke test (offscreen)
python tests/benchmark.py          # localhost throughput benchmarks
```

## Windows installer

PyInstaller does not cross-compile; the Windows build runs on Windows.
Preferred path: GitHub Actions workflow `.github/workflows/build-windows.yml`
(manual dispatch or `v*` tag) — it installs pinned dependencies, runs the
test suite, builds `VelocityDM.exe` (PyInstaller spec
`packaging/VelocityDM.spec`, bundling assets, QML, and the browser
extension), builds `VelocityDM-NativeHost.exe`, compiles
`VelocityDM-Setup.exe` with Inno Setup (`packaging/installer.iss`),
hashes it, and uploads installer + portable artifacts.

Manual build on Windows:

```bat
pip install -r requirements.txt pyinstaller==6.17.0
python tests\test_engine.py
python tests\test_regressions.py
pyinstaller --noconfirm packaging\VelocityDM.spec
pyinstaller --noconfirm --onefile --name VelocityDM-NativeHost --distpath dist\VelocityDM velocitydm\native_host.py
"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" packaging\installer.iss
certutil -hashfile packaging\Output\VelocityDM-Setup.exe SHA256
```

Output: `packaging\Output\VelocityDM-Setup.exe` (64-bit, Windows 10/11).
The installer is unsigned unless a code-signing certificate is provided;
verify the SHA-256 against the GitHub release.
