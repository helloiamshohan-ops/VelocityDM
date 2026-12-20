#!/usr/bin/env python3
"""Build validated, store-ready extension ZIPs + SHA-256 checksums.

Chromium package keeps the deterministic "key" so unpacked installs and
the native-host allowed_origins match (ID pgmkhpbgfkknnoljdlclepeoepkcblfp).
For Chrome Web Store submission, remove "key" if the store assigns its own
ID, then update allowed_origins accordingly (see BROWSER-INTEGRATION.md).
Firefox package uses manifest.firefox.json as manifest.json; permanent
install requires Mozilla signing (AMO) — unsigned builds are temporary only.
"""
import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXT = ROOT / "browser-extension"
OUT = ROOT / "dist-extensions"
FILES = ["background.js", "content.js", "popup.html", "popup.js", "options.html", "options.js"]


def build(name: str, manifest_src: str) -> Path:
    OUT.mkdir(exist_ok=True)
    manifest = json.loads((EXT / manifest_src).read_text())
    assert manifest["manifest_version"] == 3, name
    path = OUT / name
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps(manifest, indent=2))
        for f in FILES:
            z.write(EXT / f, f)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    print(f"{name} sha256={digest}")
    return path


if __name__ == "__main__":
    build("VelocityDM-Chromium-Extension.zip", "manifest.json")
    build("VelocityDM-Firefox-Extension.zip", "manifest.firefox.json")
