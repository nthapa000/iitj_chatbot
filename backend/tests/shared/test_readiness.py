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


# By default Qdrant is a required dependency (local dev and later PRs).
def test_get_checks_includes_qdrant_by_default(monkeypatch) -> None:
    monkeypatch.delenv("QDRANT_REQUIRED", raising=False)

    assert set(health.get_checks()) == {"postgres", "qdrant", "redis"}


# Before retrieval exists (PR 4.2) a deploy may run without Qdrant: the check is skipped.
def test_get_checks_skips_qdrant_when_it_is_not_required(monkeypatch) -> None:
    monkeypatch.setenv("QDRANT_REQUIRED", "false")

    assert set(health.get_checks()) == {"postgres", "redis"}


# A failing check is logged with its error type only, so an operator can tell a timeout from
# a refused connection without the secret-bearing message ever reaching a log.
def test_failing_check_logs_the_error_type_but_not_the_message(caplog) -> None:
    with caplog.at_level("WARNING", logger="askiitj.health"):
        make_client(postgres=refuses).get("/readyz")

    record = next(r for r in caplog.records if r.name == "askiitj.health")
    assert record.check == "postgres"
    assert record.error_type == "ConnectionError"
    assert "hunter2" not in caplog.text


# A check that times out is logged as a timeout.
def test_slow_check_logs_a_timeout(monkeypatch, caplog) -> None:
    monkeypatch.setitem(health.CHECK_TIMEOUT_SECONDS, "qdrant", 0.05)
    with caplog.at_level("WARNING", logger="askiitj.health"):
        make_client(qdrant=hangs).get("/readyz")

    record = next(r for r in caplog.records if r.name == "askiitj.health")
    assert record.error_type == "TimeoutError"


# A first connection to a remote store (TLS, sleeping database, distance) takes seconds,
# so readiness must wait longer than the request-path timeouts (D-024).
def test_readiness_timeouts_allow_a_slow_first_connection() -> None:
    assert all(seconds >= 5 for seconds in health.CHECK_TIMEOUT_SECONDS.values())
