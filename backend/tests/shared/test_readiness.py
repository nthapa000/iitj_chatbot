"""Tests for /readyz with fake dependency checks (PR 1.1.4). The real stack is tried by hand."""

import asyncio
import time

from fastapi.testclient import TestClient

from app.main import create_app
from app.shared import health


async def ok() -> None:
    return None


async def refuses() -> None:
    raise ConnectionError("password=hunter2 refused")


async def hangs() -> None:
    await asyncio.sleep(5)


# Build a client whose three dependency checks are the given fakes.
def make_client(postgres=ok, qdrant=ok, redis=ok) -> TestClient:
    app = create_app()
    checks = {"postgres": postgres, "qdrant": qdrant, "redis": redis}
    app.dependency_overrides[health.get_checks] = lambda: checks
    return TestClient(app)


# Everything healthy: 200 and every dependency listed as ok.
def test_readyz_is_ready_when_every_dependency_answers() -> None:
    response = make_client().get("/readyz")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "checks": {"postgres": "ok", "qdrant": "ok", "redis": "ok"},
    }


# One dependency down: 503 in the standard envelope, naming it.
def test_readyz_is_503_and_names_redis_when_redis_is_down() -> None:
    response = make_client(redis=refuses).get("/readyz")

    error = response.json()["error"]
    assert response.status_code == 503
    assert error["code"] == "UPSTREAM_UNAVAILABLE"
    assert error["details"]["failing"] == ["redis"]
    assert "redis" in error["message"]


# The error text of a failing check can hold secrets, so it never reaches the response.
def test_readyz_does_not_leak_the_failure_text() -> None:
    response = make_client(postgres=refuses).get("/readyz")

    assert "hunter2" not in response.text


# A check that hangs fails at its own timeout instead of blocking the endpoint.
def test_readyz_fails_a_slow_dependency_at_its_timeout(monkeypatch) -> None:
    monkeypatch.setitem(health.CHECK_TIMEOUT_SECONDS, "qdrant", 0.05)
    started = time.monotonic()

    response = make_client(qdrant=hangs).get("/readyz")

    assert response.status_code == 503
    assert response.json()["error"]["details"]["failing"] == ["qdrant"]
    assert time.monotonic() - started < 2


# Several failures are all reported, in a stable order.
def test_readyz_lists_every_failing_dependency() -> None:
    response = make_client(postgres=refuses, redis=refuses).get("/readyz")

    assert response.json()["error"]["details"]["failing"] == ["postgres", "redis"]
