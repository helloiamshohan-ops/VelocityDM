# VelocityDM v3 Audit Report

Audit date: 2026-12-19. Scope: repository at commit `b8af5d5` (v2.0.0) plus
concurrent in-flight fixes noted where observed, and the published installer
`VelocityDM-Setup.exe`. Installer was **not executed**; static analysis only
(pefile, 7-Zip listing, strings, REA `inspect-artifact`).

## Installer forensics

| Property | Evidence |
|---|---|
| SHA-256 | `27ab884197ecc77965f4278213e7ac5f5641fade9e4a73f2e6e4b92de2fb5930` — matches published v2.0.0 release |
| Size | 42,505,676 bytes (41 MiB) |
| Format | PE32 GUI, machine `0x14c` (x86 installer stub — normal for Inno Setup; payload is 64-bit), subsystem GUI, 11 sections |
| Installer | **Inno Setup 6.7.0** (`Inno Setup Setup Data (6.7.0)` string); messages 6.5.0 |
| Structure | 1.11 MB mapped image (`.text` 719 KB, `.rsrc` 285 KB) + **41.4 MB overlay** holding the LZMA-compressed payload. 7-Zip cannot list it as an archive (Inno format needs innoextract-class tooling) |
| Imports | kernel32 (105), user32 (16), oleaut32 (15), advapi32 (13), comctl32 (1) — classic Inno stub, no networking |
| Resources | icon, strings, RCDATA, icon group, version, manifest |
| Code signing | **None** — Authenticode security directory is empty (addr/size 0/0). SmartScreen will warn |
| ASLR/DEP | DllCharacteristics `0x8140` (dynamic base + NX + terminal-server aware) |

REA `inspect-artifact` succeeded (PE, x86, hash confirmed). Detect It Easy
could not run in this session (missing `libQt5Script.so.5` in this shell).

## What already works (verified in v2)

- Segmented downloads byte-identical in tests; pause/resume; categories;
  SQLite history/settings; clipboard detection; extension interception with
  fallback; dashboard/About; Windows CI build + Inno installer + release.
- Security fixes from the v2 audit are present: scheme allowlist, yt-dlp
  `--` separator, filename sanitization, API Host check/body cap/CORS
  restriction, password never persisted.
- In-flight v3 fixes observed during this audit: rate-limiter cap
  (`cap = max(rate, nbytes)`, engine.py:47 — low-limit deadlock fixed),
  ETag capture + `If-Range` on resume (engine.py:294,439), restart/remove
  join worker before touching `.part` (engine.py:132-151), per-download
  limiter cleanup on remove (engine.py:151), `velocitydm/native_host.py`
  appearing for native messaging.

## Findings (severity-ranked, current snapshot)

### Critical
1. **Pause→resume race (still open).** `pause()` sets status PAUSED
   immediately while the worker may still be writing; `resume()` then
   clears the shared stop event and `_pump()` can start a second worker for
   the same item/file. Two writers on one `.part` = corruption. Fix: worker
   generation counter / join-before-resume / status only PAUSED after worker
   exit acknowledgement. Same class: `cancel(delete_partial=True)` unlinks
   `.part` while workers may hold it open.
2. **Browser API auth optional.** `browser_api_token` defaults to `""`
   (store.py:29) and auth is enforced only `if api.token` (browser_api.py).
   Default install = any local process (and, via DNS-rebinding-style tricks
   despite Host check, potentially web content) can enqueue downloads.
   Fix: generate a per-install token by default, mandatory auth, native
   messaging preferred.

### High
3. **Credential persistence.** Password is dropped, but `username`, URLs
   containing `user:pass@`, and token-bearing referers persist plaintext in
   SQLite with default permissions. Basic/FTP credentials go over plaintext
   without warning. Fix: OS keyring (DPAPI on Windows), strip URL userinfo
   before persist, warn on plaintext auth.
4. **Shutdown does not join workers** (engine.py `shutdown()` only sets
   events); app exit can truncate segment state vs DB. `_threads`/`_controls`
   dicts also grow unboundedly (limiter leak fixed, these not).
5. **Extension/app port coupling.** Extension hardcodes `127.0.0.1:17999`
   in manifest host permissions + JS, while the app port is configurable —
   changing the port silently breaks integration. Native messaging removes
   this class entirely.
6. **No code signing / unpinned supply chain.** `requirements.txt` uses
   `>=` ranges, workflow actions pinned by tag not SHA, `choco install
   innosetup` unpinned, PyInstaller unpinned. Builds are not reproducible.

### Medium
7. **UI performance.** `_refresh_table()` runs every 700 ms and rebuilds all
   rows + a new `QProgressBar` per row (app.py:541ff); selection/scroll
   churn, O(n) widget churn with large histories. No model/view separation;
   Widgets UI, not QML/Fluent.
8. **Engine limits.** Fixed chunk layout at start (work-stealing across
   chunks, but no runtime splitting of a single slow chunk); unknown-size
   downloads unbounded (disk exhaustion); no per-connection throughput
   stats; HTTP/2/3 absent (urllib HTTP/1.1 only); resume splicing now
   mitigated by If-Range but needs regression tests incl. weak ETags and
   servers ignoring If-Range.
9. **Test coverage thin.** test_engine.py (117 lines) + test_gui.py (51)
   cover happy paths; no tests for 429/403/416, ETag change, range-ignored,
   restart race, rate-limit floor, browser API auth, installer. Benchmarks
   exist but IDM comparison impossible on Linux (documented honestly).
10. **Packaging.** 41 MB installer (PySide6+yt-dlp), onedir payload, no
    auto-update mechanism or update signature verification, no native-host
    registration in installer.iss yet, version resource present but
    publisher metadata minimal.

### Low
11. Duplicate "Video" nav entries (category + page), toolbar overflow hides
    Export/About at default width, settings types unvalidated (hand-edited
    DB values can crash engine), logging present but no rotation/redaction
    policy documented.

## Recommended v3 order

1. Worker lifecycle: generation tokens, join/ack on pause/cancel/restart/
   shutdown + regression tests (race, low rate limit, ETag change, 416).
2. Mandatory browser-bridge auth + native messaging host + per-browser
   extension packages; cookies only on explicit opt-in, memory-only.
3. Credential keyring storage; strip secrets from persisted URLs/referers.
4. QML/Fluent UI with model/view download list and segment details.
5. Runtime adaptive segmentation (split slow chunks), per-connection stats.
6. Pin dependencies + action SHAs, sign installer when a certificate is
   available, signed auto-update checks.
