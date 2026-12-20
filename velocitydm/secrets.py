"""Secret storage: Windows DPAPI where available, key-file cipher elsewhere.

Passwords/tokens are never stored plaintext in SQLite. On Windows the
OS-backed DPAPI (CryptProtectData, current-user scope) is used. On other
platforms a random 256-bit key in ~/.velocitydm/.key (mode 0600) drives an
HMAC-SHA256 stream cipher with authentication tag — weaker than DPAPI but
never plaintext; documented as such in SECURITY.md.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets as _secrets
import sys
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

SENSITIVE_PARAMS = {"token", "access_token", "api_key", "apikey", "key",
                    "password", "passwd", "secret", "auth", "session",
                    "sig", "signature", "expires"}


def _key_path() -> Path:
    return Path.home() / ".velocitydm" / ".key"


def _load_key() -> bytes:
    p = _key_path()
    if p.exists():
        return base64.b64decode(p.read_bytes())
    p.parent.mkdir(parents=True, exist_ok=True)
    key = _secrets.token_bytes(32)
    p.write_bytes(base64.b64encode(key))
    try:
        p.chmod(0o600)
    except OSError:
        pass
    return key


def _dpapi(data: bytes, protect: bool) -> bytes | None:
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class Blob(ctypes.Structure):
            _fields_ = [("cbData", wintypes.DWORD),
                        ("pbData", ctypes.POINTER(ctypes.c_char))]

        crypt32 = ctypes.windll.crypt32  # type: ignore[attr-defined]
        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        buf = ctypes.create_string_buffer(data, len(data))
        blob_in = Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
        blob_out = Blob()
        fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
        if not fn(ctypes.byref(blob_in), None, None, None, None, 0,
                  ctypes.byref(blob_out)):
            return None
        out = ctypes.string_at(blob_out.pbData, blob_out.cbData)
        kernel32.LocalFree(blob_out.pbData)
        return out
    except Exception:
        return None


def protect(plaintext: str) -> str:
    """AES-256-GCM (audited cryptography library) or Windows DPAPI.
    Format: aesgcm1:<base64 nonce(12)+ciphertext+tag>. Unique nonce per call."""
    if not plaintext:
        return ""
    data = plaintext.encode()
    enc = _dpapi(data, True)
    if enc is not None:
        return "dpapi:" + base64.b64encode(enc).decode()
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    nonce = _secrets.token_bytes(12)
    cipher = AESGCM(_load_key()).encrypt(nonce, data, b"velocitydm-secret-v1")
    return "aesgcm1:" + base64.b64encode(nonce + cipher).decode()


def unprotect(stored: str) -> str:
    if not stored:
        return ""
    try:
        if stored.startswith("dpapi:"):
            dec = _dpapi(base64.b64decode(stored[6:]), False)
            return dec.decode() if dec else ""
        if stored.startswith("aesgcm1:"):
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
            raw = base64.b64decode(stored[8:])
            nonce, cipher = raw[:12], raw[12:]
            return AESGCM(_load_key()).decrypt(
                nonce, cipher, b"velocitydm-secret-v1").decode()
        if stored.startswith("kf1:"):  # v4.1 legacy: decrypt-only migration path
            raw = base64.b64decode(stored[4:])
            nonce, tag, cipher = raw[:16], raw[16:32], raw[32:]
            key = _load_key()
            expect = hmac.new(key, nonce + cipher, hashlib.sha256).digest()[:16]
            if not hmac.compare_digest(tag, expect):
                return ""  # corrupted/tampered: fail closed, never guess
            stream = b""
            counter = 0
            while len(stream) < len(cipher):
                stream += hmac.new(key, nonce + counter.to_bytes(4, "big"),
                                   hashlib.sha256).digest()
                counter += 1
            return bytes(a ^ b for a, b in zip(cipher, stream)).decode()
    except Exception:
        return ""
    return ""  # unknown format (incl. legacy plaintext): do not trust


def strip_url_userinfo(url: str) -> tuple[str, str, str]:
    """Return (clean_url, username, password) with userinfo removed."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return url, "", ""
    if not parts.username:
        return url, "", ""
    host = parts.hostname or ""
    if parts.port:
        host = f"{host}:{parts.port}"
    clean = urlunsplit((parts.scheme, host, parts.path, parts.query,
                        parts.fragment))
    return clean, parts.username or "", parts.password or ""


def redact_url(url: str) -> str:
    """Strip userinfo and sensitive query params for persistence/logging."""
    clean, _, _ = strip_url_userinfo(url)
    try:
        parts = urlsplit(clean)
        q = [(k, "REDACTED" if k.lower() in SENSITIVE_PARAMS else v)
             for k, v in parse_qsl(parts.query)]
        return urlunsplit((parts.scheme, parts.netloc, parts.path,
                           urlencode(q), parts.fragment))
    except ValueError:
        return clean


def redact_text(text: str) -> str:
    import re
    text = re.sub(r"(://[^:/@\s]+):[^@\s]+@", r"\1:REDACTED@", text)
    text = re.sub(r"(?i)\b(token|password|api[_-]?key|secret|authorization)"
                  r"([=:]\s*)\S+", r"\1\2REDACTED", text)
    return text


import logging as _logging


class RedactingFilter(_logging.Filter):
    """Global log filter: secrets never reach any handler."""
    def filter(self, record: _logging.LogRecord) -> bool:
        try:
            record.msg = redact_text(str(record.msg))
            if record.args:
                record.args = tuple(
                    redact_text(a) if isinstance(a, str) else a
                    for a in record.args)
        except Exception:
            pass
        return True


def install_log_redaction() -> None:
    """Attach redaction to the velocitydm logger and every existing handler
    (handler filters also cover records propagated from child loggers)."""
    filt = RedactingFilter()
    for name in ("velocitydm", ""):
        lg = _logging.getLogger(name)
        if not any(isinstance(f, RedactingFilter) for f in lg.filters):
            lg.addFilter(filt)
        for handler in lg.handlers:
            if not any(isinstance(f, RedactingFilter) for f in handler.filters):
                handler.addFilter(filt)
