#!/bin/bash
# Register the VelocityDM native messaging host on Linux/macOS.
# Edit com.velocitydm.host.json first: set "path" to the host executable
# (e.g. a wrapper running: python3 -m velocitydm.native_host)
# and allowed_origins to your extension ID.
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
case "$(uname -s)" in
  Darwin)
    CHROME="$HOME/Library/Application Support/Google/Chrome/NativeMessagingHosts"
    EDGE="$HOME/Library/Application Support/Microsoft Edge/NativeMessagingHosts"
    BRAVE="$HOME/Library/Application Support/BraveSoftware/Brave-Browser/NativeMessagingHosts"
    FIREFOX="$HOME/Library/Application Support/Mozilla/NativeMessagingHosts"
    ;;
  *)
    CHROME="$HOME/.config/google-chrome/NativeMessagingHosts"
    EDGE="$HOME/.config/microsoft-edge/NativeMessagingHosts"
    BRAVE="$HOME/.config/BraveSoftware/Brave-Browser/NativeMessagingHosts"
    FIREFOX="$HOME/.mozilla/native-messaging-hosts"
    ;;
esac
for dest in "$CHROME" "$EDGE" "$BRAVE"; do
  mkdir -p "$dest"
  cp "$DIR/com.velocitydm.host.json" "$dest/com.velocitydm.host.json"
done
mkdir -p "$FIREFOX"
cp "$DIR/com.velocitydm.host.firefox.json" "$FIREFOX/com.velocitydm.host.json"
echo "VelocityDM native host registered for Chrome, Edge, Brave, and Firefox."
