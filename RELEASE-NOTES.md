# VelocityDM v4.3.2 — Native Messaging Host Fix
Developed by Shohan Khan (helloiamshohan@gmail.com)

Fixes "Specified native messaging host not found" in Chrome: the host
manifest contained a hardcoded C:\Program Files path, which is wrong for
per-user installs. The installer now generates both Chromium and Firefox
host manifests at install time with the actual installation path
(JSON-escaped), and the Firefox allowed_extensions ID now matches the
extension's gecko ID.

After installing this version, restart Chrome and the extension should
report Connected (VelocityDM app must be running, tray is fine).
