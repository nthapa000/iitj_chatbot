"""The degradation level an operator forces on every instance (DESIGN section 15, p76)."""

import asyncio
import logging

from app.shared.redis import get_redis

KEY = "ops:degrade_level"  # set with redis-cli; delete it to let the signals choose again
LEVELS = ("0", "1", "2", "3", "4")
REDIS_TIMEOUT_SECONDS = 0.2

log = logging.getLogger("askiitj.ops")


# The forced level, or None when nothing is forced or Redis cannot be asked.
async def forced_level() -> int | None:
    try:
        async with asyncio.timeout(REDIS_TIMEOUT_SECONDS):
            stored = await get_redis().get(KEY)
    except Exception as error:  # the switch must never be the reason a question fails
        log.warning("degrade level unreadable", extra={"error_type": type(error).__name__})
        return None
    return int(stored) if stored in LEVELS else None
