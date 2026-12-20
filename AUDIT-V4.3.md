# VelocityDM v4.3.0 Audit (baseline 094d563 / v4.2.0)

| ID | Severity | Finding | Status | Evidence |
|---|---|---|---|---|
| B1 | High | Interception relied only on URL extension | FIXED | MIME-based eligibility incl. extensionless/query-string downloads, small-image guard |
| B2 | High | No idempotency: duplicate browser events could duplicate downloads | FIXED | request_id (UUID) extension→host→app dedupe; handledDownloadIds set |
| B3 | High | Native host crashed on non-dict message | FIXED | handle() type guard; test_browser_bridge |
| B4 | Medium | No store-ready extension packages | FIXED | packaging/build_extension_packages.py, validated MV3 zips + SHA-256 |
| B5 | Medium | Installer gave no browser integration status | FIXED | browser detection + report file + dialog; silent installs stay silent |
| B6 | Medium | Real-browser tests Chrome/Edge/Brave/Firefox | BLOCKED | no browser automation infrastructure |
| B7 | Medium | Store publication (Web Store/Edge/AMO) | BLOCKED | no store developer credentials; packages + instructions provided |
| B8 | Medium | Code signing | BLOCKED | no certificate |

Ack-before-cancel and browser fallback unchanged and preserved: browser
download is cancelled only after explicit app acceptance.
