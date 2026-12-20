# VelocityDM v4.1.0 Audit Ledger (baseline 69d50c6 / v4.0.0)

| ID | Severity | Finding | Status | Evidence |
|---|---|---|---|---|
| C1 | Critical | Generation IDs recorded but not enforced in write loop | FIXED | engine._run(generation), stale-generation check before every write; test_stress |
| C2 | Critical | Join timeout could allow .part reuse under live writer | FIXED (v4) | _join_worker returns bool, callers abort |
| H1 | High | Passwords/URL userinfo/referer tokens plaintext in SQLite | FIXED | secrets.py DPAPI/keyfile, store redaction+encryption; test_security |
| H2 | High | Browser token plaintext at rest; non-constant-time compare | FIXED | encrypted settings, hmac.compare_digest, legacy token rotation; test_security |
| H3 | High | _notify swallowed persistence errors | FIXED | logged + item.error surfaced |
| H4 | High | Content-Range validation start-only, malformed ignored | FIXED (v4) | strict regex start/end/total |
| H5 | High | Weak ETag sent in If-Range | FIXED (v4) | engine header guard |
| H6 | High | Extension-ID placeholder | FIXED (v4) | deterministic ID pgmkhpbgfkknnoljdlclepeoepkcblfp |
| M1 | Medium | DB integrity/permissions | FIXED | integrity_check + chmod 600, rollback on failed save |
| M2 | Medium | Log redaction | PARTIALLY FIXED | redact_text/redact_url utilities + tests; not yet a global logging filter |
| M3 | Medium | QML visual validation on Windows scales | OPEN/BLOCKED | no Windows GUI environment; load test only |
| M4 | Medium | Real-browser interception tests | BLOCKED | no browser automation infrastructure |
| M5 | Medium | Code signing | BLOCKED | no certificate |
| M6 | Medium | HTTP/2/3, auto-update | OPEN | not implemented, not advertised |
| L1 | Low | Actions pinned by tag not SHA | OPEN | least-privilege permissions set |

No Critical/High findings remain open. Medium items above are documented
limitations, not hidden.
