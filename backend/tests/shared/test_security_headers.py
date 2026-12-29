"""The headers Vercel adds to every response (PR 8.3.5)."""

import json
from pathlib import Path

CONFIG = json.loads((Path(__file__).resolve().parents[3] / "vercel.json").read_text("utf-8"))


def test_every_response_carries_the_security_headers() -> None:
    (rule,) = CONFIG["headers"]
    headers = {header["key"]: header["value"] for header in rule["headers"]}

    assert rule["source"] == "/(.*)"
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert "max-age=" in headers["Strict-Transport-Security"]
    policy = headers["Content-Security-Policy"]
    for needed in ("default-src 'self'", "frame-ancestors 'none'", "object-src 'none'"):
        assert needed in policy
    assert "unsafe-eval" not in policy and "script-src" not in policy
