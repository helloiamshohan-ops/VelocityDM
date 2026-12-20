# VelocityDM Browser Integration v4

Sends downloads from your browser to the Velocity Download Manager desktop
app. Preferred transport is **Native Messaging** (`com.velocitydm.host`),
with automatic fallback to the loopback HTTP API
(`http://127.0.0.1:17999`). If the app is not running, the browser
downloads normally — interception never loses a file: the browser copy is
cancelled only after VelocityDM acknowledges acceptance.

## Install the extension

**Chrome / Edge / Brave (and other Chromium browsers)**

1. Start Velocity Download Manager.
2. Open `chrome://extensions` (Edge: `edge://extensions`, Brave: `brave://extensions`).
3. Enable **Developer mode**, click **Load unpacked**, select this folder.
4. The extension ID is fixed by the `key` field in `manifest.json` and is
   always **`pgmkhpbgfkknnoljdlclepeoepkcblfp`** on every Chromium browser
   and machine. No ID lookup or editing is needed; the native host
   manifest already authorizes exactly this ID.

**Firefox**

1. Copy `manifest.firefox.json` over `manifest.json` in a copy of this folder.
2. `about:debugging#/runtime/this-firefox` → **Load Temporary Add-on** →
   select `manifest.json`. Permanent installs must be signed via
   addons.mozilla.org.

## Register the native messaging host

The host is `velocitydm/native_host.py` (packaged as
`VelocityDM-NativeHost.exe` in the Windows build). Templates and installers
are in `native-host/`:

1. `native-host/com.velocitydm.host.json` is ready to use:
   `allowed_origins` is preset to
   `chrome-extension://pgmkhpbgfkknnoljdlclepeoepkcblfp/` (the fixed
   extension ID above). Only adjust `path` if you installed VelocityDM
   somewhere other than the default location. The Windows installer
   registers this automatically. Firefox uses
   `com.velocitydm.host.firefox.json` (`allowed_extensions` is preset).
2. Windows: run `native-host\install-host.bat` — writes HKCU registry keys:
   - Chrome: `HKCU\Software\Google\Chrome\NativeMessagingHosts\com.velocitydm.host`
   - Edge: `HKCU\Software\Microsoft\Edge\NativeMessagingHosts\com.velocitydm.host`
   - Brave: `HKCU\Software\BraveSoftware\Brave-Browser\NativeMessagingHosts\com.velocitydm.host`
   - Firefox: `HKCU\Software\Mozilla\NativeMessagingHosts\com.velocitydm.host`
3. Linux/macOS: run `native-host/install-host.sh` — copies the manifests
   into each browser's `NativeMessagingHosts` directory.

Without the host registered, the extension transparently uses the HTTP API.

## Features

- Download interception for configurable file types, with enable toggle
  (options page and popup).
- **Per-site allowlist/blocklist** (options page). Blocklist wins; a
  non-empty allowlist intercepts only those sites.
- **Authenticated downloads (opt-in):** enable "Send site cookies" in
  options; the browser asks for the optional `cookies` permission. Cookies
  for the download's own origin are sent with that one request and never
  stored by the extension.
- Right-click a link/media → **Download with VelocityDM**; right-click a
  page or use the popup → **Download all links** (max 100, deduplicated).
- Popup: connection status, active/queued/speed (when the app exposes
  `/status`), automatic-capture toggle, download-all, settings.
- Optional security token for the HTTP fallback (`X-Velocity-Token`
  header). The native host reads its token from
  `~/.velocitydm/browser_token` if present.

## App-side API contract

Native host messages (extension → host → app):

- `{"type":"ping"}` → host `GET /ping` → ack `{"ok":bool,"type":"ping"}`
- `{"type":"status"}` → host `GET /status` → ack merges app JSON
  (expected fields: `active`, `queued`, `speed_bps`); `404` → `ok:false`
- `{"type":"download","url","referer","filename","cookies"?}` → host
  `POST /download` with the same fields (minus `type`) → ack
  `{"ok":true}` only after the app accepts

HTTP API (fallback, loopback only):

- `GET /ping` → `200 {"app":"VelocityDM","ok":true}` (token checked if set)
- `GET /status` → `200 {"active":n,"queued":n,"speed_bps":n}` (new in v3;
  extension degrades gracefully on 404)
- `POST /download` JSON `{"url","referer","filename","cookies"?}` +
  optional `X-Velocity-Token` → `200` accept / `401` bad token / `400`
  invalid. App must apply `cookies` as a `Cookie` header for that download
  only and must not persist or log them.
- CORS preflight must allow `Content-Type` and `X-Velocity-Token` from
  extension origins.
