# Security Policy — Velocity Download Manager

Developed by Shohan Khan · helloiamshohan@gmail.com

## Reporting

Report vulnerabilities privately to **helloiamshohan@gmail.com**. Please do
not open a public issue for an unpatched security flaw. Include the version,
reproduction steps, and impact.

## Security model

- **Browser bridge:** Native Messaging is the preferred channel. The
  loopback HTTP fallback (`127.0.0.1`, default port 17999) requires a
  per-install cryptographically random token (`X-Velocity-Token`),
  generated on first run and stored in `~/.velocitydm/browser_token`
  (mode 0600 where the OS supports it). Requests with a missing/invalid
  token are rejected; the bridge must never serve unauthenticated requests.
  Additional hardening: loopback-only bind, Host-header validation,
  64 KB request-body cap, CORS restricted to extension origins.
- **Ack-before-cancel:** the extension cancels a browser download only after
  the desktop app acknowledges acceptance. If the app is offline, the
  browser downloads normally — downloads are never silently lost.
- **Cookies:** forwarded only when the user explicitly enables the opt-in,
  scoped to the download URL's origin, held in memory only, never persisted
  or logged.
- **Credentials:** per-download passwords are memory-only and stripped
  before persistence. Do not put credentials in URLs you save to history;
  URL userinfo and token-bearing referers may persist in the local SQLite
  database (known limitation, see `AUDIT-V4.md` V3-H3). Basic auth over
  plain HTTP and FTP credentials are sent in cleartext by those protocols —
  prefer HTTPS.
- **Input validation:** URL scheme allowlist (http/https/ftp), filename
  sanitization against path traversal, yt-dlp invoked with `--` separator
  (no argument injection), TLS certificate verification always on.
- **DRM/access controls:** VelocityDM does not bypass DRM, paywalls, or
  website access controls. Media downloading works only where technically
  and legally permitted.

## Known limitations

- The Windows installer is **not code-signed** (no signing certificate);
  Windows SmartScreen will warn. Verify the published SHA-256 before running.
- The bridge token and download history live in the user profile
  (`~/.velocitydm/`); anyone with access to your Windows account can read
  them. OS-backed secret storage (DPAPI) is planned, not yet shipped.
- No signed auto-update mechanism yet; only install updates from the
  official GitHub releases and verify checksums.

## Supported versions

Only the latest release receives security fixes.
