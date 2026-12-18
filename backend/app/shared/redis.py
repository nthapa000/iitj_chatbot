"""Async Redis client: one per process, created on first use."""

from functools import lru_cache

from redis.asyncio import Redis

from app.config import Settings


# Shared client built from REDIS_URL; strings are returned as text, not bytes.
@lru_cache
def get_redis() -> Redis:
    return Redis.from_url(Settings().redis_url.get_secret_value(), decode_responses=True)
