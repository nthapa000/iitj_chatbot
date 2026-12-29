"""The Redis side of the caches. A cache that cannot be reached is only a miss (C13)."""

import asyncio
import json
import logging

from app.shared.public import get_redis

TTL_SECONDS = 24 * 60 * 60  # DESIGN section 9.3
REDIS_TIMEOUT_SECONDS = 0.2

log = logging.getLogger("askiitj.cache")


async def read(key: str) -> dict | None:
    try:
        async with asyncio.timeout(REDIS_TIMEOUT_SECONDS):
            stored = await get_redis().get(key)
        return json.loads(stored) if stored else None
    except Exception as error:  # the cache must never be the reason a question fails
        log.warning("cache unreadable", extra={"error_type": type(error).__name__})
        return None


async def write(key: str, value: dict) -> None:
    try:
        async with asyncio.timeout(REDIS_TIMEOUT_SECONDS):
            await get_redis().set(key, json.dumps(value, ensure_ascii=False), ex=TTL_SECONDS)
    except Exception as error:
        log.warning("cache not written", extra={"error_type": type(error).__name__})
