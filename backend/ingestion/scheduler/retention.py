"""The daily clean-up of everything that has passed its time (PR 8.3.1)."""

from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncEngine

from app.chat.public import purge_answers
from app.shared.public import purge_audit

AUDIT_KEPT = timedelta(days=3 * 365)


async def purge_expired(engine: AsyncEngine, at: datetime) -> dict[str, int]:
    removed = await purge_answers(engine, at)
    async with engine.begin() as connection:
        removed["audit_log"] = await purge_audit(connection, at - AUDIT_KEPT)
    return removed
