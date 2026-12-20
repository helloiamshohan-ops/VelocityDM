"""Security tests: secrets, redaction, persistence hygiene, auth."""
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from velocitydm.models import DownloadItem
from velocitydm.secrets import protect, redact_text, redact_url, unprotect
from velocitydm.store import Store


def main() -> None:
    # Secret roundtrip + tamper fails closed
    enc = protect("hunter2-password")
    assert enc.startswith(("aesgcm1:", "dpapi:")), enc[:12]
    assert "hunter2" not in enc and unprotect(enc) == "hunter2-password"
    assert protect("hunter2-password") != enc  # unique nonce
    assert unprotect(enc[:-4] + "AAAA") == ""
    assert unprotect("plaintext-legacy") == ""
    print("secret storage OK")

    # URL / referer redaction
    u = redact_url("https://user:pass@example.com/f.zip?token=abc123&x=1")
    assert "pass" not in u and "abc123" not in u and "x=1" in u, u
    assert "REDACTED" in redact_text("GET https://u:p@h/ token=xyz")
    print("redaction OK")

    # Persistence: no plaintext password/userinfo/token in SQLite file
    tmp = Path(tempfile.mkdtemp())
    store = Store(tmp / "t.db")
    item = DownloadItem(url="https://user:secretpw@example.com/f.zip",
                        save_dir=str(tmp), password="secretpw",
                        referer="https://example.com/?session=tok123")
    store.save(item)
    settings = store.get_settings()
    settings["browser_api_token"] = "bridge-token-123"
    store.save_settings(settings)
    raw = (tmp / "t.db").read_bytes()
    for needle in (b"secretpw", b"tok123", b"bridge-token-123"):
        assert needle not in raw, f"plaintext leak: {needle}"
    loaded = store.load_all()
    assert loaded and loaded[0].password == "secretpw"  # decrypts in memory
    assert store.get_settings()["browser_api_token"] == "bridge-token-123"
    print("persistence hygiene OK")

    # Legacy plaintext token is rotated (cleared), never trusted
    db = sqlite3.connect(str(tmp / "t.db"))
    db.execute("INSERT OR REPLACE INTO settings VALUES ('browser_api_token', ?)",
               (json.dumps("legacy-plain"),))
    db.commit(); db.close()
    assert Store(tmp / "t.db").get_settings()["browser_api_token"] == ""
    print("legacy token rotation OK")
    # Log redaction: captured logs must not contain secrets
    import io, logging
    from velocitydm.secrets import install_log_redaction
    install_log_redaction()
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    lg = logging.getLogger("velocitydm.test")
    lg.addHandler(handler); lg.setLevel(logging.INFO); lg.propagate = False
    # filter lives on velocitydm parent; attach same filter to handler path
    from velocitydm.secrets import RedactingFilter
    handler.addFilter(RedactingFilter())
    lg.info("fetch https://user:topsecret@example.com/f?token=abc123 password=hunter2")
    out = stream.getvalue()
    assert "topsecret" not in out and "hunter2" not in out, out
    print("log redaction OK")
    print("ALL SECURITY TESTS PASSED")


if __name__ == "__main__":
    main()
