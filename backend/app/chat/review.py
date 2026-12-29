"""The answers students turned down, waiting for the owner to look at them (FR13, flow F3)."""

from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

REVIEWER = "owner"
# Oldest first. Only a thumbs down is ever "open" (chat.history).
OPEN = """
    select feedback_id, message_id as answer_id, reason, comment from feedback
    where review_status = 'open' order by created_at, feedback_id
"""
CLOSE = """
    update feedback
    set review_status = :verdict, reviewer = :reviewer, fixed_chunk_id = cast(:chunk as uuid)
    where feedback_id = :feedback_id
"""


@dataclass(frozen=True)
class Flag:
    feedback_id: str
    answer_id: str
    reason: str | None
    comment: str | None  # masked when it was stored


async def open_flags(engine: AsyncEngine) -> list[Flag]:
    async with engine.connect() as connection:
        found = await connection.execute(text(OPEN))
        return [Flag(**row) for row in found.mappings()]


# The verdict is "correct", "wrong" or "gone"; a wrong answer may name the passage that answers.
async def close_flag(
    engine: AsyncEngine, feedback_id: str, verdict: str, fixed_chunk_id: str | None = None
) -> None:
    values = {"feedback_id": feedback_id, "verdict": verdict, "reviewer": REVIEWER}
    async with engine.begin() as connection:
        await connection.execute(text(CLOSE), values | {"chunk": fixed_chunk_id})
