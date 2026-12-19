"""Readiness: can this instance reach Postgres, Qdrant and Redis right now?"""

import asyncio
import logging
from collections.abc import Awaitable, Callable

import httpx
from fastapi import APIRouter, Depends
from sqlalchemy import text

from app.config import Settings
from app.shared.db import get_engine
from app.shared.errors import AppError, ErrorCode
from app.shared.redis import get_redis

router = APIRouter()
logger = logging.getLogger("askiitj.health")

Check = Callable[[], Awaitable[None]]

# Seconds each dependency may take before it counts as down. Readiness has its own, longer
# limits: a first connection to a remote store takes seconds. The request-path timeouts of
# DESIGN section 13 (Redis 200 ms, Postgres 3 s, Qdrant 2 s) apply to chat calls, not here (D-024).
CHECK_TIMEOUT_SECONDS = {"postgres": 10.0, "qdrant": 10.0, "redis": 10.0}


# Postgres is ready when a trivial query succeeds.
async def check_postgres() -> None:
    async with get_engine().connect() as connection:
        await connection.execute(text("select 1"))


# Qdrant is ready when its health endpoint answers 200.
async def check_qdrant() -> None:
    settings = Settings()
    api_key = settings.qdrant_api_key.get_secret_value()
    headers = {"api-key": api_key} if api_key else {}
    async with httpx.AsyncClient(headers=headers) as client:
        response = await client.get(f"{settings.qdrant_url}/healthz")
        response.raise_for_status()


# Redis is ready when it answers PING.
async def check_redis() -> None:
    await get_redis().ping()


# The checks the endpoint runs (Qdrant only if required); tests replace this dependency with fakes.
def get_checks() -> dict[str, Check]:
    checks: dict[str, Check] = {"postgres": check_postgres, "redis": check_redis}
    if Settings().qdrant_required:
        checks["qdrant"] = check_qdrant
    return checks


# Run one check within its timeout and return "ok" or "down" (never the error text).
# The log gets the error type only: the message can contain a password or a host.
async def run_check(name: str, check: Check) -> str:
    try:
        await asyncio.wait_for(check(), CHECK_TIMEOUT_SECONDS[name])
    except Exception as error:
        logger.warning(
            "readiness check failed", extra={"check": name, "error_type": type(error).__name__}
        )
        return "down"
    return "ok"


# Readiness for the load balancer: 200 if every dependency is up, else 503 naming the ones down.
@router.get("/readyz")
async def readyz(checks: dict[str, Check] = Depends(get_checks)) -> dict:
    results = await asyncio.gather(*(run_check(name, check) for name, check in checks.items()))
    statuses = dict(zip(checks, results, strict=True))

    failing = [name for name, state in statuses.items() if state == "down"]
    if failing:
        message = f"Some services are not ready: {', '.join(failing)}."
        raise AppError(
            ErrorCode.UPSTREAM_UNAVAILABLE, message, {"failing": failing, "checks": statuses}
        )
    return {"status": "ready", "checks": statuses}
