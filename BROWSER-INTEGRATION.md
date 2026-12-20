# Browser Integration — Velocity Download Manager

Supported browsers: **Google Chrome, Microsoft Edge, Brave, Mozilla Firefox**.

## How it works

The extension talks to the desktop app over **Native Messaging**
(`com.velocitydm.host`, preferred) with a token-authenticated loopback HTTP
fallback (`http://127.0.0.1:17999`). A browser download is cancelled only
after the app acknowledges acceptance; if VelocityDM isn't running, the
browser downloads normally and nothing is lost.

Features: automatic capture of common file types (toggleable), context-menu
"Download with VelocityDM" for links/images/media, download-all-links,
per-site allowlist/blocklist, file-type filtering, duplicate detection,
optional cookie forwarding (explicit opt-in, origin-scoped, memory-only),
and a popup showing connection status, live speed, and active/queued counts.

## Setup

1. Install and launch VelocityDM once (this generates the bridge token and,
   on Windows, the installer has already registered the native host).
2. **Chrome / Edge / Brave:** open `chrome://extensions` (Edge:
   `edge://extensions`, Brave: `brave://extensions`), enable Developer
   mode, **Load unpacked**, select the `browser-extension/` folder
   (installed under the app directory, or from the repository).
3. **Firefox:** `about:debugging` → This Firefox → Load Temporary Add-on →
   select `browser-extension/manifest.firefox.json`. Permanent Firefox
   installation requires AMO signing.
4. Click the extension icon: the popup should show **Connected**. If it
   shows disconnected, start VelocityDM and use the popup/options
   diagnostics; check that the native-host manifest's `allowed_origins`
   contains the extension ID shown on the extensions page.

## Manual native-host registration (source installs)

Windows: run `browser-extension/native-host/install-host.bat`.
Linux/macOS: run `browser-extension/native-host/install-host.sh`.
These write the per-browser `NativeMessagingHosts` registration pointing at
`VelocityDM-NativeHost` and the host manifest JSON. Uninstalling the
Windows package removes the registry keys automatically.

## Troubleshooting

- **Popup says disconnected:** VelocityDM not running, bridge disabled in
  Settings, or native host not registered. The HTTP fallback also requires
  the app running on the default port 17999 — if you changed
  `browser_api_port`, native messaging still works but the fallback does not.
- **Downloads not intercepted:** check the capture toggle, file-type list,
  and per-site blocklist in extension options.
- **Authenticated downloads fail:** enable cookie forwarding in extension
  options (you'll be asked for the cookies permission); cookies are used
  for that download only and never stored.
- VelocityDM respects DRM and website access controls; protected streams
  cannot be downloaded.
