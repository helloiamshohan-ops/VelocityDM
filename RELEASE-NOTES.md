# VelocityDM v4.3.1 — Persistent Tray, Always-Available Extension
Developed by Shohan Khan (helloiamshohan@gmail.com)

Note: v4.3.0 was already published; this release builds on it without
overwriting it.

- Close button minimizes to System Tray; engine + browser bridge keep
  running. Tray menu: Open, Show Downloads, Pause All, Resume All,
  Browser Integration Status, Settings, Exit. Only Exit terminates.
- Single-instance lock: second launch does not duplicate engine/bridge.
- Health monitor restarts the localhost bridge if it stops.
- Extension heartbeat + on-demand native reconnect after service-worker
  suspension; connection status is never faked.
- Root cause of "VelocityDM is not running" while app was open: HTTP
  fallback requires the bridge token, which defaults empty in extension
  options, so fallback ping returned 401. Native Messaging (token from
  the app's token file) is the primary path; ensure the extension is
  installed with the deterministic ID so the host authorizes it.

Installer unsigned (no certificate). Real-browser and Windows 10/11
separate validation remain BLOCKED (no such environments here).
