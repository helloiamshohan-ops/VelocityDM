# VelocityDM Browser Integration v2

Sends downloads from your browser to the Velocity Download Manager desktop
app over a loopback-only local API (`http://127.0.0.1:17999`). If the app is
not running, the browser downloads normally — interception never loses a file.

## Install

**Chrome / Edge / Brave (and other Chromium browsers)**

1. Start Velocity Download Manager.
2. Open `chrome://extensions` (Edge: `edge://extensions`, Brave: `brave://extensions`).
3. Enable **Developer mode**, click **Load unpacked**, select this folder.

**Firefox**

1. Start Velocity Download Manager.
2. Copy `manifest.firefox.json` over `manifest.json` in a copy of this folder
   (or rename it), then open `about:debugging#/runtime/this-firefox` →
   **Load Temporary Add-on** → select `manifest.json`.
   For a permanent install the add-on must be signed via addons.mozilla.org.

## Features

- Download interception for configurable file types (options page), with an
  enable/disable toggle.
- Right-click a link, video, audio, or image → **Download with VelocityDM**.
- Right-click a page (or use the toolbar popup) → **Download all links on
  this page** (up to 100 matching links, duplicates removed).
- Toolbar popup shows live connection status (ping with reconnect check).
- Optional security token: set the same token in the extension options and
  in VelocityDM Settings → Browser. It is sent as the `X-Velocity-Token`
  header; the app rejects requests without it when a token is configured.

## App-side API contract

- `GET /ping` → `200 {"app":"VelocityDM","ok":true}` (token checked if set).
- `POST /download` with JSON `{"url","referer","filename"}` and optional
  `X-Velocity-Token` header → `200 {"ok":true}` on accept, `401` on bad
  token, `400` on invalid URL. The extension cancels the browser download
  only after a `200`.
- CORS preflight (`OPTIONS`) must allow `Content-Type` and `X-Velocity-Token`.
