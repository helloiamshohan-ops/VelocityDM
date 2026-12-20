# VelocityDM v4 Audit Report

Audit date: 2026-12-19. Baseline: commit `8bf407f` (v3.0.0 tag) — the
actual tagged source, not release notes. Method: full source read of
`velocitydm/*.py`, `velocitydm/qml/Main.qml`, `browser-extension/`,
`packaging/`, `.github/workflows/build-windows.yml`, `tests/`, plus
reconciliation against `AUDIT-V3.md` (which audited v2.0.0, commit `b8af5d5`).

**Status key:** FIXED = verified in baseline source (and test where noted);
PARTIALLY FIXED = mitigation present, residual risk remains; OPEN = not
addressed in baseline. Items marked **[being addressed in v4]** have fixes
in flight in the v4 working tree at audit time; they are *not* claimed as
verified here — verification belongs to the v4 test report.

## 1. Reconciliation of AUDIT-V3 findings

### V3-C1 (Critical) Pause→resume two-writer race — PARTIALLY FIXED [being addressed in v4]
- Evidence: `engine.resume()` joins the worker before clearing the stop
  event (`engine.py:102-105`); `cancel(delete_partial=True)` joins before
  unlink (`engine.py:113-124`); `restart()`/`remove()` join before touching
  `.part` (`engine.py:134-155`).
- Residual: `_join_worker()` (`engine.py:129-132`) discards the join result —
  a worker blocked >10 s in a network read (socket timeout is 60 s) or disk
  write survives the timeout and the caller proceeds to unlink/reuse the
  `.part` anyway. No generation/ownership token, so a stale worker cannot
  be distinguished from a current one. `pause()` still marks PAUSED before
  worker exit (harmless only because resume joins).
- Reproduction: pause during a stalled read, resume within the stall;
  or restart while a segment thread is blocked in `resp.read()`.
- Impact: two writers / unlink-under-writer → corrupted or mixed-version file.
- Fix strategy (v4): join returns success/failure and callers abort file
  operations on failure; per-download generation IDs; stale workers check
  generation before writing. Regression: rapid pause/resume/restart/cancel
  stress with blocked reads, hash-verified.

### V3-C2 (Critical) Browser API auth optional — PARTIALLY FIXED [being addressed in v4]
- Evidence: app auto-generates a token on first run
  (`app.py:185-192`, `secrets.token_urlsafe(24)`, written to
  `~/.velocitydm/browser_token` mode 0600) and passes it to `BrowserAPI`.
- Residual: enforcement is still conditional — `if api.token and header !=
  token` (`browser_api.py` do_GET/do_POST). Any path that constructs the API
  with an empty token (settings cleared, token file unreadable, future code)
  silently serves unauthenticated requests. Fails open, not closed.
  Token comparison is `!=`, not constant-time.
- Fix strategy (v4): reject unconditionally when token missing/invalid
  (fail closed), `hmac.compare_digest`. Tests: missing/invalid/rotated token.

### V3-H3 (High) Credential persistence — PARTIALLY FIXED
- Evidence: `password` and `cookies` are stripped in `models.to_dict()`
  (`models.py:125-130`) and never persisted; cookies memory-only.
- Residual: `username`, URL-embedded `user:pass@`, and token-bearing
  `referer` still persist plaintext in SQLite (`store.py`, default file
  permissions, no DPAPI/keyring). Basic auth over `http://` and FTP
  credentials are sent without a plaintext warning (`engine._headers`,
  `_download_ftp`). Browser token sits in the settings table plaintext.
- Fix strategy: strip URL userinfo before persist (keep in memory), redact
  referer query tokens, restrict DB file permissions, DPAPI-wrap token on
  Windows, warn on plaintext auth schemes.

### V3-H4 (High) Shutdown doesn't join; dict leaks — PARTIALLY FIXED
- Evidence: `shutdown()` sets all stop events and joins each worker with a
  5 s timeout (`engine.py:157-162`); per-download limiter popped on remove.
- Residual: join timeouts are ignored (same root cause as V3-C1);
  `_threads`/`_controls` entries are never removed in `remove()`
  (`engine.py:150-155` pops only `items` and the limiter) — unbounded growth
  over a long session with many downloads.
- Fix strategy: treat join timeout as failure, pop control/thread entries.

### V3-H5 (High) Extension/app port coupling — PARTIALLY FIXED
- Evidence: native messaging is now the preferred bridge
  (`velocitydm/native_host.py`, extension `connectNative`), removing the
  port dependency on the happy path; installer registers the host for
  Chrome/Edge/Brave/Firefox (`packaging/installer.iss` [Registry]).
- Residual: HTTP fallback still hardcodes `127.0.0.1:17999`
  (`browser-extension/background.js:8`, `manifest.json` host permissions)
  while `browser_api_port` is configurable — changing the port silently
  breaks the fallback. Baseline host manifest shipped an extension-ID
  placeholder in `allowed_origins`, so native messaging could not work
  out of the box for Chromium browsers. **[being addressed in v4:
  deterministic extension ID]**
- Fix strategy: deterministic extension ID from a pinned manifest `key`,
  guided setup/diagnostics, document fallback port coupling.

### V3-H6 (High) Unsigned / unpinned supply chain — PARTIALLY FIXED
- Evidence: `requirements.txt` pinned (`PySide6==6.12.1`,
  `yt-dlp==2026.12.12`); workflow pins Python 3.12.10, PyInstaller 6.17.0,
  Inno Setup 6.7.0, sets least-privilege `permissions: contents: read`,
  hashes the installer in CI.
- Residual: GitHub Actions still pinned by tag (`actions/checkout@v4` etc.),
  not commit SHA; no hash-pinned requirements (`--require-hashes`);
  installer remains **unsigned** (no certificate available — documented,
  SmartScreen warning expected); no signed auto-update.
- Fix strategy: SHA-pin actions, hash-pin deps, sign when a certificate
  exists, verified-update channel before advertising auto-update.

### V3-M7 (Medium) UI performance / no QML — PARTIALLY FIXED [being addressed in v4]
- Evidence: QML frontend exists (`velocitydm/qml/Main.qml`, 172 lines;
  `qml_app.py` backend) with sidebar pages, stat cards, download cards,
  dark/light; `tests/test_qml.py` loads it offscreen in CI.
- Residual: QML is opt-in (`run.py --qml`); the default Widgets UI still
  rebuilds all table rows + progress bars every 700 ms (`app.py` refresh).
  QML pages beyond list/About are filters over one list, not full pages;
  no visual review at multiple scales/DPIs has been recorded; load test ≠
  UX validation.
- Fix strategy (v4): expand QML pages/actions, keep Widgets fallback until
  QML is validated with real download actions.

### V3-M8 (Medium) Engine limits — PARTIALLY FIXED [being addressed in v4]
- Fixed in v3: chunk-level retry/requeue (work stealing from failed/slow
  chunks, `engine.py` worker/pull_worker), ETag/Last-Modified capture +
  `If-Range` + fresh-restart on validator change (`engine.py:300,445-468`),
  rate-limiter deadlock (debt model, `engine.py:39-56`, regression-tested).
- Residual: Content-Range validation checks only the start offset and
  silently ignores malformed headers (`engine.py:469-477`,
  `except (IndexError, ValueError): pass`); end/total unverified — a lying
  server can splice wrong bytes. Weak ETags (`W/"…"`) are sent in `If-Range`,
  which RFC 9110 forbids (strong comparison required) — servers may ignore
  or mis-handle. No runtime splitting of a single slow chunk; unknown-size
  downloads unbounded (disk exhaustion); no per-connection stats; HTTP/1.1
  only (urllib) — HTTP/2/3 not implemented and not advertised.
- Fix strategy (v4): strict full Content-Range validation (malformed =
  error), never send weak ETag in If-Range (fall back to Last-Modified or
  fresh restart), deterministic tests for 200/206/416/429/malformed/truncated.

### V3-M9 (Medium) Thin tests — PARTIALLY FIXED
- Evidence: `tests/test_regressions.py` (rate-limiter deadlock, ETag/range/
  checksum, scheme allowlist), `tests/test_qml.py`, engine + GUI tests run
  in Windows CI before packaging.
- Residual: no tests for 429/403/416 handling, malformed Content-Range,
  weak ETag, worker races under blocked reads, browser API auth rejection,
  native-host protocol against the real app, installer install/upgrade/
  uninstall. Benchmarks are localhost-only; IDM comparison impossible here
  (documented, no superiority claim).
- Fix strategy: expand deterministic local-server test matrix (v4).

### V3-M10 (Medium) Packaging — PARTIALLY FIXED
- Evidence: installer registers native host (HKCU, `uninsdeletekey` cleanup),
  version info + publisher + 64-bit enforcement in `installer.iss`, native
  host built as `VelocityDM-NativeHost.exe` in CI, QML + extension bundled
  via `packaging/VelocityDM.spec` datas.
- Residual: installer grew to ~125 MB (QML deps); no auto-update; packaged
  executable itself not smoke-tested in CI (only source tests); no
  install/upgrade/uninstall verification recorded.
- Fix strategy: CI smoke-test the packaged exe, document size, update
  mechanism with hash/signature verification before shipping it.

### V3-L11 (Low) UX/doc nits — OPEN (partially)
- README title still said "Ultimate Edition (v2.0.0)" in baseline while
  `__version__`/installer said 3.0.0 — version metadata mismatch.
  **[addressed by v4 docs]** Toolbar overflow, duplicate Video nav, and
  unvalidated settings types remain open in baseline.

## 2. New findings in v3.0.0 baseline

### N1 (High) `_notify` swallows all persistence errors
- `engine._notify` (`engine.py:194-198`) catches bare `Exception: pass`
  around `on_update` (SQLite save). Disk-full/DB-corruption during a
  download is invisible; segment state silently diverges from disk and
  resume-after-crash can trust stale offsets.
- Fix: log with redaction, surface persistent-failure state on the item,
  never silently drop the final completion save.

### N2 (High) Segment progress accounting is not atomic across threads
- `item.downloaded = sum(s.downloaded …)` recomputed unsynchronized from
  every segment thread (`engine.py` `_download_segment`); `seg.downloaded`
  incremented while `_run`/UI read it. GIL makes this mostly benign for
  display, but completion checks (`seg.complete`) and persisted state can
  observe torn values; speed stats can go negative/wrong.
- Fix: lock or per-segment ownership with a single aggregator.

### N3 (Medium) Probe/segment validator inconsistency
- ETag is captured at probe time (`engine.py:300`) but segment responses'
  ETags are never compared; a mid-download content change across segments
  (CDN inconsistency) can assemble a mixed-version file that passes size
  checks. Only the SHA-256 checksum (when user supplies one) catches it.
- Fix: compare ETag on every 206; mismatch → fresh restart.

### N4 (Medium) Redirects can downgrade / cross to unexpected hosts
- urllib follows redirects by default, including https→http downgrade and
  to loopback/private addresses (SSRF-adjacent for browser-supplied URLs).
  Scheme allowlist is checked only on the initial URL.
- Fix: redirect handler enforcing scheme allowlist + no downgrade; consider
  blocking private/loopback targets for browser-originated downloads.

### N5 (Medium) Native host trusts local API response shape; no origin check in host
- `native_host.py` forwards to the loopback API with the token file; it does
  not verify which extension origin invoked it (browser enforces
  `allowed_origins`, but a mis-registered manifest widens this). Combined
  with the baseline placeholder ID, registration correctness is the whole
  security boundary. **[being addressed in v4: deterministic ID]**
- Fix: validate message schema/size (partially present), document that
  `allowed_origins` must contain exactly the pinned extension ID.

### N6 (Medium) Settings values unvalidated
- Hand-edited/legacy DB settings (e.g. `max_concurrent: "x"`,
  `connections_per_download: 10000`) flow into `int()` calls in the pump/
  engine; some crash, some create absurd thread counts. No schema/clamping
  in `store.get_settings()`.
- Fix: typed validation + clamping on load.

### N7 (Medium) FTP resume trusts local file size
- `_download_ftp` resumes from `.part` size with no server-side identity
  check (no MDTM/size validation); a changed remote file splices silently.
  FTP credentials are plaintext by protocol, no warning.
- Fix: verify SIZE/MDTM before REST, warn on FTP auth.

### N8 (Low) Logging has no redaction/rotation policy
- Engine logs filenames/URLs; URLs may embed tokens. No documented
  redaction. Fix: redact userinfo/query secrets, cap log size.

### N9 (Low) QML backend reuses engine internals
- `qml_app.Backend` pokes `engine._controls` directly and duplicates
  item-restore logic from `app.py`; two frontends can drift. Fix: shared
  application-core service both UIs call.

## 3. What is verified working in baseline

- Segmented download byte-identical, pause/resume, categories, SQLite
  history/settings, clipboard detection, extension interception with
  ack-before-cancel fallback, native host protocol (stub-tested), QML load
  in Windows CI, Inno installer + GitHub release pipeline.
- Security present: scheme allowlist, yt-dlp `--` separator, filename
  sanitization, API Host check + 64 KB body cap + extension-only CORS,
  password/cookies never persisted, TLS verification on, loopback-only bind.

## 4. Remaining limitations (honest)

- Unsigned installer (no certificate) → SmartScreen warnings.
- No HTTP/2/3, no signed auto-update, no runtime chunk splitting,
  localhost-only benchmarks, no IDM head-to-head claim.
- Windows 10 vs 11 and install/upgrade/uninstall matrix not yet evidenced;
  CI covers one Windows runner image.
- Items marked **[being addressed in v4]** require v4 test evidence before
  being reclassified FIXED.
