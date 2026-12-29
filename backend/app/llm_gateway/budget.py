"""The day's spend on chat models, counted in Redis so that every instance sees it (AGENTS 3c)."""

import asyncio
import logging

from app.shared.public import AppError, ErrorCode, get_redis, today

REDIS_TIMEOUT_SECONDS = 0.2
KEEP_SECONDS = 48 * 60 * 60
# What this process spent, by day: the floor when Redis cannot be asked.
spent_here: dict[str, float] = {}

log = logging.getLogger("askiitj.llm")

# The counter this process adds to.
ledger = "spend"


# Count this process's calls apart, so that they do not use up the students' day.
def keep_apart(name: str) -> None:
    global ledger
    ledger = f"spend-{name}"


def day_key() -> str:
    return f"llm:{ledger}:{today().isoformat()}"


# US dollars spent today, as far as we can tell.
async def spent() -> float:
    key = day_key()
    try:
        async with asyncio.timeout(REDIS_TIMEOUT_SECONDS):
            stored = await get_redis().get(key)
    except Exception as error:  # the guard must never be the reason a question fails
        log.warning("spend counter unreachable", extra={"error_type": type(error).__name__})
        stored = None
    return max(spent_here.get(key, 0.0), float(stored or 0))


# Refuse a call once the day's money is used up.
async def check(limit_usd: float) -> None:
    if await spent() >= limit_usd:
        log.warning("daily model budget spent")
        message = "Today's limit for written answers is used up. Please try again tomorrow."
        raise AppError(ErrorCode.BUDGET_EXCEEDED, message)


async def add(cost_usd: float) -> None:
    key = day_key()
    spent_here[key] = spent_here.get(key, 0.0) + cost_usd
    try:
        async with asyncio.timeout(REDIS_TIMEOUT_SECONDS):
            redis = get_redis()
            await redis.incrbyfloat(key, cost_usd)
            await redis.expire(key, KEEP_SECONDS)
    except Exception as error:
        log.warning("spend counter unreachable", extra={"error_type": type(error).__name__})
