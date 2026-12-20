# VelocityDM v4.3.3 — Native Host Manifest Location Fix
Developed by Shohan Khan (helloiamshohan@gmail.com)

Real root cause of "Specified native messaging host not found": PyInstaller
places bundled data under _internal\, so the registry pointed at
{app}\browser-extension\native-host\com.velocitydm.host.json, a file that
does not exist. The installer now generates the host manifests at
{app}\com.velocitydm.host.json (and .firefox.json) with the actual install
path, and the registry points there. CI now validates that the manifest
file exists and its path target exists after silent install.

After installing, fully restart the browser; the extension should report
Connected while VelocityDM is running (tray is fine).
