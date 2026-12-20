# Changelog — Velocity Download Manager

Developed by Shohan Khan · helloiamshohan@gmail.com

## 4.0.0 — Ultimate Edition (in development)

Hardening release driven by `AUDIT-V4.md`:

- Worker lifecycle: generation IDs so stale workers cannot write to a newer
  download session; join timeouts treated as failure — `.part` files are
  never reused/unlinked while a worker may still write.
- Strict Content-Range validation (start, end, total; malformed = error);
  weak ETags never sent in `If-Range`.
- Browser bridge fails closed: missing/invalid token always rejected.
- Deterministic extension ID so native-host registration works out of the
  box; expanded QML frontend.
- New documentation: AUDIT-V4, SECURITY, BUILD, INSTALLATION,
  BROWSER-INTEGRATION, CHANGELOG.

## 3.0.0 — Ultimate Edition

- Full audit (`AUDIT-V3.md`) of v2.0.0 and its installer (static analysis).
- Critical fixes: rate-limiter deadlock at low limits (debt model),
  pause/resume/restart worker races (join before reuse), ETag/Last-Modified
  validation with `If-Range` and safe fresh-restart, chunk-level
  retry/requeue (work stealing), per-download limiter cleanup, graceful
  shutdown joining workers. Regression tests added.
- Browser integration rebuilt around a Native Messaging Host
  (`VelocityDM-NativeHost.exe`, registered by the installer for
  Chrome/Edge/Brave/Firefox) with HTTP fallback, auto-generated bridge
  token, per-site allow/block lists, opt-in cookie forwarding
  (memory-only), popup with live status/speed/counts.
- New Qt Quick/QML frontend (`run.py --qml`); Widgets UI remains default.
- Packaging: pinned dependencies, least-privilege CI, installer version
  info and 64-bit enforcement. Installer ~125 MB, unsigned.

## 2.0.0 — Ultimate Edition

- Adaptive segmented engine: ~4× more chunks than workers, work stealing,
  file-size-aware connection count (1–32), 429/Retry-After, fatal-4xx
  fail-fast, SHA-256 verification, duplicate detection, speed limits,
  priorities, queues and scheduler.
- Premium dashboard UI (sidebar pages, stat cards, speed chart), dark/light
  themes, categories, clipboard monitoring, tray notifications,
  import/export, shutdown/sleep after downloads with confirmation.
- Browser extension (Chrome/Edge/Brave MV3 + Firefox variant) with
  configurable interception and token-authenticated loopback API.
- Video/audio via yt-dlp (format presets, subtitles, playlists).
- Windows packaging pipeline: PyInstaller + Inno Setup + GitHub Actions;
  first published `VelocityDM-Setup.exe` (41 MB).
- Security audit (`SECURITY-AUDIT.md`) and fixes: scheme allowlist, yt-dlp
  argument-injection guard, filename sanitization, API Host/body/CORS
  hardening.
- Reproducible localhost benchmarks (`BENCHMARKS.md`); no IDM comparison
  claimed.
