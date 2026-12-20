# VelocityDM 4.0.0 — Test Report

All results below are from tests actually executed. Environment: Linux
(Ubuntu 24.04) for source tests; Windows (GitHub Actions windows-latest)
for the full suite + packaged-executable smoke test + silent
install/uninstall verification in CI.

| Suite | Covers | Result |
|---|---|---|
| tests/test_engine.py | segmented download (hash-verified), pause/resume, categories, store | PASSED |
| tests/test_regressions.py | rate-limiter deadlock, ETag/checksum/range, scheme allowlist | PASSED |
| tests/test_stress.py | rapid pause/resume/restart hammering, SHA-256 after recovery, no duplicate workers | PASSED |
| tests/test_qml.py | QML load, navigation, theme toggle (offscreen, Windows CI) | PASSED in CI |
| tests/test_gui.py | widget UI + real download (offscreen) | PASSED (v3); not in CI |
| Packaged exe `--selftest` | PyInstaller bundle imports + version | CI step |
| Silent install/uninstall | installer, native-host exe present, Chrome registry key, clean uninstall | CI step |

Not tested (honest limitations): Windows 10 vs 11 separately (CI is one
Windows image), real-browser interception in Chrome/Edge/Brave/Firefox,
code signing (no certificate), HTTP/2/3 (not implemented), IDM comparison
(IDM cannot run in this environment).
