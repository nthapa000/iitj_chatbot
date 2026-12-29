"""How often one student or address may ask, and the tokens a student may use in a day.

Fixed windows counted in Redis under `rl:*`. When Redis cannot be asked, this process counts on
its own, so that a lost cache never removes the limit.
"""

import asyncio
import hashlib
import logging
import time

from fastapi import Request

from app.config import Settings
from app.identity.tokens import User
from app.shared.public import AppError, ErrorCode, get_redis

MINUTE, HOUR, DAY = 60, 3600, 86400
IST_OFFSET = 19800  # days start at midnight in India
REDIS_TIMEOUT_SECONDS = 0.2
MAX_LOCAL_KEYS = 10_000
# What this process counted: key to (when it ends, count).
counted_here: dict[str, tuple[float, int]] = {}

log = logging.getLogger("askiitj.identity")


# The student, or a hash of the address a guest asks from.
def caller(user: User | None, request: Request) -> str:
    if user:
        return f"u:{user.counted_as or user.user_id}"
    address = request.client.host if request.client else "unknown"
    # Vercel writes this header itself; anywhere else the client could.
    if Settings().vercel_env:
        address = request.headers.get("x-forwarded-for", "").split(",")[0].strip() or address
    return f"ip:{hashlib.sha256(address.encode()).hexdigest()[:32]}"


def count_here(key: str, amount: int, ttl: int) -> int:
    now = time.time()
    if len(counted_here) >= MAX_LOCAL_KEYS:
        for stale in [name for name, (ends, _) in counted_here.items() if ends <= now]:
            del counted_here[stale]
    ends, total = counted_here.get(key, (now + ttl, 0))
    counted_here[key] = (ends, total + amount)
    return total + amount


# The window's count after adding `amount`.
async def count(key: str, amount: int, ttl: int) -> int:
    local = count_here(key, amount, ttl)
    try:
        async with asyncio.timeout(REDIS_TIMEOUT_SECONDS):
            redis = get_redis()
            total = await redis.incrby(key, amount)
            await redis.expire(key, ttl)
    except Exception as error:  # the limit must never be the reason a question fails
        log.warning("rate counter unreachable", extra={"error_type": type(error).__name__})
        return local
    return max(total, local)


# The window we are in, and how long until the next one.
def window(seconds: int) -> tuple[int, int]:
    now = int(time.time()) + IST_OFFSET
    return now // seconds, seconds - now % seconds


def refuse(code: ErrorCode, message: str, wait: int) -> AppError:
    headers = {"Retry-After": str(wait)}
    return AppError(code, message, {"retry_after": wait}, headers)


# Count one question against the minute and the day. A guest gets fewer a minute.
async def check_rate(who: str, signed_in: bool) -> None:
    settings = Settings()
    per_minute = settings.user_rate_per_min if signed_in else settings.guest_rate_per_min
    for seconds, limit in ((MINUTE, per_minute), (DAY, settings.user_rate_per_day)):
        number, wait = window(seconds)
        if await count(f"rl:{who}:{seconds}:{number}", 1, seconds) > limit:
            message = "Too many questions. Please wait a little and try again."
            raise refuse(ErrorCode.RATE_LIMITED, message, wait)


# Count one list lookup (D-096): the student, or a guest's address, a few an hour and a day; and
# all who ask from one address together, so that new accounts do not give new lookups.
async def check_lookups(user: User | None, request: Request) -> None:
    settings = Settings()
    who, address = caller(user, request), caller(None, request)
    limits = [
        (who, HOUR, settings.lookup_rate_per_hour),
        (who, DAY, settings.lookup_rate_per_day),
        (f"all:{address}", DAY, settings.lookup_address_rate_per_day),
    ]
    for name, seconds, limit in limits:
        number, wait = window(seconds)
        if await count(f"rl:{name}:lookup:{seconds}:{number}", 1, seconds) > limit:
            message = "Too many list lookups. Please try again later."
            raise refuse(ErrorCode.RATE_LIMITED, message, wait)


def token_key(who: str) -> str:
    return f"rl:{who}:tokens:{window(DAY)[0]}"


async def check_tokens(who: str) -> None:
    if await count(token_key(who), 0, DAY) >= Settings().llm_user_daily_tokens:
        message = "You have used today's written answers. Please try again tomorrow."
        raise refuse(ErrorCode.BUDGET_EXCEEDED, message, window(DAY)[1])


async def add_tokens(who: str, tokens: int) -> None:
    await count(token_key(who), tokens, DAY)
