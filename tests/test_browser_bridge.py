"""Browser bridge tests: native-host validation + API auth/idempotency surface."""
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from velocitydm import native_host
from velocitydm.browser_api import BrowserAPI


def main() -> None:
    # Native host rejects bad schemes / malformed messages, forwards valid ones
    captured = {}

    def fake_api(method, path, payload=None):
        captured.update(payload or {})
        return True, {"ok": True}

    native_host._api = fake_api
    assert native_host.handle({"type": "download", "url": "file:///etc/passwd"})["ok"] is False
    assert native_host.handle({"type": "bogus"})["ok"] is False
    assert native_host.handle("not-a-dict")["ok"] is False
    ack = native_host.handle({"type": "download",
                                      "url": "https://example.com/f.zip",
                                      "request_id": "req-1"})
    assert ack["ok"] is True and captured["request_id"] == "req-1"
    print("native host validation OK")

    # HTTP bridge: fail-closed auth
    received = []
    api = BrowserAPI(0, on_download=received.append, token="s3cret-token",
                     status_provider=lambda: {"active": 0, "queued": 0, "speed_bps": 0})
    # Bind ephemeral: patch port by starting then reading actual port
    api.port = 18199
    api.start()
    try:
        def call(path, token=None, body=None):
            req = urllib.request.Request(
                f"http://127.0.0.1:18199{path}",
                data=json.dumps(body).encode() if body else None,
                headers={"Content-Type": "application/json",
                         **({"X-Velocity-Token": token} if token else {})},
                method="POST" if body else "GET")
            try:
                with urllib.request.urlopen(req, timeout=5) as r:
                    return r.status
            except urllib.error.HTTPError as e:
                return e.code

        assert call("/ping") == 401                      # missing token
        assert call("/ping", token="wrong") == 401       # invalid token
        assert call("/ping", token="s3cret-token") == 200
        assert call("/download", token="s3cret-token",
                    body={"url": "https://example.com/a.zip",
                          "request_id": "r1"}) == 200
        assert received and received[0]["request_id"] == "r1"
        print("bridge auth OK")
    finally:
        api.stop()
    print("ALL BROWSER BRIDGE TESTS PASSED")


if __name__ == "__main__":
    main()
