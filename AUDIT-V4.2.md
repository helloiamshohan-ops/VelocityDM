# VelocityDM v4.2.0 Audit Ledger (baseline d19293e / v4.1.0)

| ID | Severity | Finding | Status | Evidence |
|---|---|---|---|---|
| C1 | Critical | Generation check-then-write race (check not atomic with write) | FIXED | per-download ownership lock; check+write atomic, invalidation under same lock; test_stress hash-verified |
| H1 | High | Custom HMAC stream cipher for secrets | FIXED | AES-256-GCM via cryptography 50.0.2, unique nonce, versioned format, kf1 decrypt-only migration; test_security |
| H2 | High | Log redaction utilities not globally applied | FIXED | RedactingFilter installed on velocitydm/root loggers+handlers; captured-log scan test |
| M1 | Medium | No DB schema version | FIXED | PRAGMA user_version=2 |
| M2 | Medium | QML visual validation / DPI scales | BLOCKED | no Windows GUI environment |
| M3 | Medium | Real-browser interception (Chrome/Edge/Brave/Firefox) | BLOCKED | no browser automation infrastructure |
| M4 | Medium | Code signing | BLOCKED | no certificate |
| M5 | Medium | HTTP/2/3, auto-update | OPEN | not implemented/advertised |
| L1 | Low | Actions pinned by tag not SHA | OPEN | least-privilege permissions |
| L2 | Low | Windows 10 vs 11 separate validation | BLOCKED | single CI Windows image |

Zero Critical/High open. Blocked items remain BLOCKED, not relabeled.
