# VelocityDM Security & Reliability Audit

Scope: `velocitydm/*.py` + `browser-extension/` as of 2026-12-19 (Phase 2 work
was in flight during the audit; line numbers are approximate). Read-only audit,
no code changed. Severity: Critical / High / Medium / Low.

## Critical

### C1. Unauthenticated local API with wildcard CORS = drive-by downloads
`browser_api.py:44-53` returns `Access-Control-Allow-Origin: *` and answers
preflight for any origin; `do_POST` (62-77) has no token, no Origin/Host
check. Any website the user visits can `fetch('http://127.0.0.1:17999/download',
{method:'POST', headers:{'Content-Type':'application/json'}, body:…})` and
queue an arbitrary download that auto-starts (`app.py` `_on_browser_download`
→ `confirm=False`). The duplicate prompt only fires for an identical
URL+filename already in the list. Loopback binding stops LAN attackers, not
the browser. Also enables DNS-rebinding-style access (no Host validation)
and port-squatting: any local process that binds 17999 first receives the
extension's URLs/referers.
**Fix:** generate a per-install random token (stored in settings/keyring),
require `X-Velocity-Token` header from the extension; drop CORS entirely
(extension fetch with `host_permissions` doesn't need it) or allowlist
`chrome-extension://<id>` / `moz-extension://` origins; validate `Host`
is `127.0.0.1:<port>`; optionally confirm-first-download-from-new-origin.

### C2. No URL scheme allowlist in Add dialog / engine → `file://` local file read
`dialogs.py:74-88` accepts any URL; `engine.py:_probe/_download_segment`
pass it to `urllib` opener, which happily opens `file:///etc/passwd` (or
`C:\Users\…`) and copies it into the download folder. Batch import and the
browser API do check schemes; the main dialog, clipboard-confirm path, and
engine itself do not. Combined with C1-style inputs or a pasted link this is
a local-file disclosure/copy primitive, and `ftp://` to internal hosts is
SSRF-adjacent (see M4).
**Fix:** enforce `scheme in {http, https, ftp}` in `DownloadItem.__post_init__`
or `engine.add()` (defense in depth, not just UI), reject URLs with embedded
credentials or control characters.

### C3. yt-dlp argument injection via video URL
`video.py:21-23` builds `["yt-dlp", "-f", fmt, "--newline", "-o", tpl, url]`
with no `--` separator. A URL like `--exec=touch /tmp/pwn` (or `--config-location`,
`-o…`) is parsed as an option → arbitrary command execution via `--exec`.
The video dialog (`app.py:add_video`) does no scheme validation either.
**Fix:** insert `"--"` before the URL, allowlist http/https, and validate
`fmt` against a pattern (it's user settings, lower risk).

## High

### H1. Content-Disposition filename bypasses sanitization (Windows traversal)
`models.py:96` sanitizes at construction, but `engine.py:_download` later
assigns `item.filename = name_hint` directly. `_filename_from_disposition`
(engine.py, end) uses `Path(name).name`, which on POSIX does **not** split
backslashes: a server sending `filename="..\..\Startup\evil.exe"` yields a
traversing path when the app runs on Windows (the primary target). Also
unhandled: RFC 5987 `filename*=UTF-8''…`, quoted semicolons, reserved names
(`CON`, `PRN`, `AUX`, `NUL`, `COM1`…), >255-char names, bidi/RTLO spoofing
(`invoice\u202Eexe.pdf`).
**Fix:** run every filename assignment through `sanitize_filename`, extend it
for reserved names/length/bidi controls, parse `filename*` properly
(`email.message` / `urllib` helpers).

### H2. Credentials: plaintext at rest around the edges
Password itself is correctly never persisted (`models.py:128`), but:
- URLs containing `user:pass@host` are persisted verbatim in SQLite, shown in
  Properties, and copied by "Copy URL".
- `username` and `referer` (often token-bearing) persist in plaintext.
- Proxy setting may embed credentials, persisted plaintext (`store.py`).
- DB file/dir get default permissions; no `0o600`, no keyring/DPAPI.
- Basic auth + FTP login go over plaintext http/ftp without warning
  (`engine.py:_headers`, `_download_ftp`).
**Fix:** strip userinfo from stored URL (move to credential fields), store
secrets in OS keyring (`keyring` lib → Windows Credential Manager), chmod
data dir, warn/block credential use over http/ftp.

### H3. Browser API request-size / slowloris DoS
`browser_api.py:72` `self.rfile.read(length)` with attacker-controlled
`Content-Length`: huge value → memory exhaustion; negative → `read(-1)`
blocks until EOF; `ThreadingHTTPServer` spawns unbounded threads; no socket
timeout; url/filename/referer lengths unbounded.
**Fix:** cap body at e.g. 64 KiB (413 above), reject negative/missing length,
set handler timeout, cap field lengths, consider single-threaded server.

### H4. Symlink / `.part` pre-planting and overwrite races
`part_path` is predictable (`<filename>.part` in the save dir). Segment
workers `open(part_path, "wb"/"r+b")` and `truncate(size)` following
symlinks — a pre-planted symlink in a shared download folder gets its target
truncated/overwritten with downloaded content. Finalize does
`exists()`-check then `os.replace` (TOCTOU; two same-name downloads race;
broken symlink at target is silently replaced). `cancel(delete_partial)` and
`restart` `unlink` while workers may still hold/write the file.
**Fix:** open with `O_CREAT|O_EXCL` for new `.part` (unique suffix incl.
download id), refuse if `part_path.is_symlink()`, finalize with
`os.link`/rename-no-replace semantics or re-check under a per-directory lock.

### H5. Restart/pause/resume races corrupt downloads
`restart()` sets stop, sleeps 50 ms, unlinks `.part`, clears state, requeues
— old segment threads are never joined and can keep writing into the new
file. Double `resume()`/resume-while-stopping can start two `_run` threads
for one item writing the same `.part`. `pause/cancel/resume` mutate
`item.status` outside `_lock`; `_pump`/`_scheduler_loop`/`find_duplicate`
iterate `items` while GUI thread adds/removes (RuntimeError risk).
`item.downloaded` and shared `speed_state` dict are mutated by all segment
workers unsynchronized.
**Fix:** per-item state machine guarded by one lock; join worker thread
before restart/delete; generation counter so stale workers abort; compute
`downloaded` from segments on read instead of shared counter.

## Medium

### M1. Resume splices different file versions (no validator)
`etag` field exists but is never populated or sent; no `If-Range`. If the
server file changes between pause and resume, segments from two versions are
spliced into a corrupt file (checksum only if user supplied one). Range
validation checks start offset only — not end/total; a lying
`Content-Length` drives `truncate(size)` (disk-fill via sparse file is
limited, but single-connection/no-range downloads write unboundedly with no
free-space or max-size check → disk exhaustion).
**Fix:** store ETag/Last-Modified at probe, send `If-Range` on resume,
restart cleanly on 200-instead-of-206 or validator change; check
`shutil.disk_usage` before preallocating; cap unknown-size downloads by
free space.

### M2. Header injection / malformed inputs
Referer/User-Agent/username from API/dialogs are placed into headers
unsanitized (CRLF → urllib raises, failing the download; validate early).
Empty `save_dir` in dialog → downloads land in CWD. Settings values from DB
are type-unvalidated (`int(settings["max_concurrent"])` crashes on corrupt/
hand-edited DB; `category_dirs` assumed dict). `DownloadItem.from_dict`
filters keys but not types.
**Fix:** validate at boundaries (dialog accept, API, store load) with
coercion + defaults; strip CR/LF from header values.

### M3. Resource leaks
`_threads`, `_controls`, and module-global `_item_limiters` grow forever
(per-download entries never removed). `_probe_ftp` leaks the FTP connection
on exception (no `finally: ftp.quit()/close()`); HTTPError responses in
`_download_segment`/`_probe` aren't closed. yt-dlp subprocess has no timeout
or kill path. `BrowserAPI.stop()` calls `shutdown()` from the GUI thread
(blocks up to poll interval; deadlock if ever called from a handler thread).
**Fix:** clean up per-item registries on remove/complete; `contextlib.closing`
everywhere; subprocess timeout + terminate on app exit.

### M4. SSRF / internal-network reach
API, batch, and clipboard accept `http://127.0.0.1/…`, `http://169.254.169.254/…`,
LAN hosts. For a user-driven downloader this is partly by design, but with
C1 it lets websites probe/download from localhost services (response saved
to disk, timing observable). Redirects to internal addresses likewise.
**Fix:** after C1's token, optionally block private/loopback targets unless
user enables "allow local network downloads"; re-check redirect targets if
using a custom redirect handler.

### M5. Extension reliability/security notes
`background.js`: interception cancels the browser download only after the
async POST succeeds (good fallback), but `suggest()` is called immediately —
race can let both proceed (duplicate) or cancel after completion.
Hardcoded port 17999 vs configurable app port → silent breakage when changed.
Action click sends any tab URL (incl. internal pages; API scheme check saves
it). Permissions are reasonably minimal (`downloads`, `contextMenus`,
`activeTab`, loopback host only — good). No token (see C1), no
`externally_connectable` (good, web pages can't message it directly).
**Fix:** token + configurable port via options page; use
`onCreated`+pause pattern or accept the race and dedupe server-side.

### M6. Shutdown-after-downloads logic
`app.py` ~399: confirmation dialog present (good), argv-list subprocess, no
shell (good). But it also fires after *failed* downloads, is unreachable when
notifications are disabled (early return above it), `/h` is hibernate not
sleep, and a modal prompt from a background event can surprise.
**Fix:** move out of notification path; only on all-completed; countdown
with cancel instead of modal.

## Low

- **L1. SQL injection: none found.** All queries parameterized (`store.py`).
  DB has no WAL/busy_timeout — concurrent save storms may hit "database is
  locked" on slow disks; JSON-blob schema makes integrity checks hard.
- **L2. Import/export & archive extraction: not present** in current code —
  no zip-slip surface. If Phase 2 adds list import, validate schema, cap
  entries, re-sanitize filenames/save_dirs, never import credentials.
- **L3. TLS is correct** (`ssl.create_default_context()`, verification on).
  No pinning needed. HTTP downloads aren't flagged to the user.
- **L4. Clipboard monitor** prompts before downloading (good); dialog shows
  full URL (spoofing via lookalike/long URLs possible). Reading clipboard on
  every change is a privacy surface — keep opt-in default documented.
- **L5. Logging** (`engine.py`) logs filename + error; ensure URLs with
  userinfo/tokens never reach log files once file logging is added.
- **L6. Misc:** `PropertiesDialog` shows full URL incl. possible credentials;
  `/ping` fingerprints the app to any local/website caller (see C1);
  `filename_from_url` doesn't handle `filename*` or trailing-slash names;
  duplicate detection is exact URL+filename only.

## Done well

- Loopback-only API bind; extension host permission scoped to loopback.
- Password field masked, password never persisted to DB/export.
- TLS verification on by default; `Accept-Encoding: identity` avoids
  decompression bombs; Range start-offset validation; 429/Retry-After and
  fatal-vs-retryable HTTP classification.
- Filename sanitization exists for dialog/browser paths; finalize renames
  instead of overwriting existing files; `.part` + atomic `os.replace`.
- Parameterized SQL; corrupt DB rows skipped on load; interrupted downloads
  reload as Paused (crash recovery).
- yt-dlp via argv list (no shell); shutdown via argv list with confirmation;
  clipboard downloads require confirmation; duplicate-download prompt.
- Engine callbacks marshalled to GUI thread via Qt signals.

## Priority order

1. C1 token + CORS removal (drive-by download is the headline risk).
2. C2 scheme allowlist in engine; C3 yt-dlp `--` + scheme check.
3. H1 sanitize Content-Disposition names (Windows traversal).
4. H5 join-before-restart + state lock (data corruption).
5. H3 API body cap; H4 `O_EXCL` `.part`; H2 credential hygiene.
6. M1 If-Range resume validation; M3 leak cleanup.
