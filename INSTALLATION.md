# Installing Velocity Download Manager

Developed by Shohan Khan · helloiamshohan@gmail.com

## Windows (recommended)

1. Download `VelocityDM-Setup.exe` from the
   [GitHub releases](https://github.com/helloiamshohan-ops/VelocityDM/releases).
2. Verify its SHA-256 against the value published with the release.
3. Run the installer. It is **not code-signed**, so Windows SmartScreen may
   warn: choose **More info → Run anyway** only if the hash matches.
4. Options during setup: desktop shortcut, start with Windows. Start Menu
   shortcut is always created. The installer also registers the Native
   Messaging Host for Chrome, Edge, Brave, and Firefox (per-user registry
   keys under `HKCU\Software\…\NativeMessagingHosts\com.velocitydm.host`),
   removed cleanly on uninstall.
5. Launch VelocityDM, then set up the browser extension — see
   [BROWSER-INTEGRATION.md](BROWSER-INTEGRATION.md).

Requirements: Windows 10 or 11, 64-bit. User data (history, settings,
bridge token) is stored in `%USERPROFILE%\.velocitydm\` and is preserved
across upgrades and uninstall.

## Upgrade

Run the newer installer over the existing installation; history, settings,
and unfinished downloads are preserved.

## Uninstall

Windows Settings → Apps → Velocity Download Manager → Uninstall. This
removes the application and the native-host registry keys. Your data in
`.velocitydm` and downloaded files are left untouched; delete them manually
if you want a full removal.

## From source (developers / Linux / macOS)

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python run.py          # or: run.py --qml
```

See [BUILD.md](BUILD.md) for packaging details.
