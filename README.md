# Velocity Download Manager — Ultimate Edition (v2.0.0)

Developed by **Shohan Khan** · helloiamshohan@gmail.com

An independent, advanced download manager in the spirit of Internet Download
Manager — built from scratch (no proprietary code or assets) after analyzing
IDM's public website and the user-supplied installer with REA/Ghidra.
Analysis notes: `../idm-analysis/` (exe-analysis, website-features, architecture).

## Features

- Adaptive segmented downloading: files split into ~4x more chunks than
  workers, fast connections steal work from slow/stalled ones; connection
  count auto-optimized by file size (1–32)
- Smart HTTP handling: 429 + Retry-After, fatal 4xx fail-fast, 416/range
  validation, exponential backoff; SHA-256 checksum verification;
  duplicate detection; per-download + global speed limits; priorities
- Pause / resume (segment state persisted in SQLite, survives app restart),
  restart, cancel, retry with exponential backoff
- Real-time speed, progress bar, ETA; global speed limit
- Categories (Compressed, Documents, Music, Programs, Video, Images, Other)
  with per-category folders, Completed/Unfinished views
- Download queue + per-download scheduler (start at a chosen date/time)
- Batch URL import, clipboard monitoring for downloadable links
- Browser integration: MV3 extension (Chrome/Edge) intercepts downloads and
  adds a context-menu entry, talking to a loopback-only local API
- Video downloading via yt-dlp where technically and legally permitted
- HTTP/HTTPS/FTP, proxy support, per-download referer and login credentials
- Download history, properties dialog, completion/failure notifications,
  system tray, dark/light themes, full settings (general/connection/browser)

## Run from source

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt   # Windows: .venv\Scripts\pip
.venv/bin/python run.py
```

Requires Python 3.10+. Data (history/settings) lives in `~/.velocitydm/`.

## Windows installer

PyInstaller does not cross-compile, so the Windows build runs on Windows:
push this repo to GitHub and run the **Build Windows Installer** workflow
(`.github/workflows/build-windows.yml`) — it tests, builds `VelocityDM.exe`
with the app icon, compiles `VelocityDM-Setup.exe` with Inno Setup
(`packaging/installer.iss`), and uploads both as artifacts.

Manual build on Windows:

```bat
pip install -r requirements.txt pyinstaller
pyinstaller --noconfirm packaging\VelocityDM.spec
"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" packaging\installer.iss
```

## Browser extension

1. Start VelocityDM (browser API on `127.0.0.1:17999` by default).
2. Chrome/Edge → Extensions → Developer mode → Load unpacked →
   select the `browser-extension/` folder.
3. Downloads of common file types are intercepted; right-click any link →
   "Download with VelocityDM". If the app isn't running, the browser
   downloads normally.

## Tests

```bash
python tests/test_engine.py   # segmented download, pause/resume, store
```

## Architecture

- `velocitydm/engine.py` — stdlib segmented engine (Range requests,
  preallocated `.part` file, per-segment threads, rate limiter, scheduler)
- `velocitydm/models.py` — download item/segment models, categories
- `velocitydm/store.py` — SQLite history + settings
- `velocitydm/app.py` — PySide6 main window, tray, clipboard, notifications
- `velocitydm/dialogs.py` — add-download, properties, settings
- `velocitydm/browser_api.py` — loopback API for the extension
- `velocitydm/video.py` — yt-dlp integration

## Known limitations

- Segments are fixed at download start (IDM re-splits dynamically); very
  uneven segment speeds can leave a slow tail.
- No DRM/protected-stream downloading, no RTSP/MMS (IDM doesn't support
  RTSP either), no site-grabber wizard yet.
- Credentials entered per download are kept in memory only, not persisted.
