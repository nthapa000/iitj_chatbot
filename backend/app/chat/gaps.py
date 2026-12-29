"""The questions that got no answer, which show what the documents are missing (FR13)."""

from dataclasses import dataclass
from datetime import date

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

# Weeks are Indian weeks, from Monday. Small talk and refused messages are not gaps.
UNANSWERED = """
    select cast(date_trunc('week', a.created_at at time zone 'Asia/Kolkata') as date) as week,
           coalesce(q.rewritten, q.text_masked) as question
    from messages a join messages q on q.message_id = a.message_id || '_q'
    where a.role = 'assistant' and a.status = 'not_found' and a.created_at >= :since
      and a.intent not in
          ('chit_chat', 'personal', 'off_topic', 'injection', 'distress', 'abuse', 'list_lookup')
    order by a.created_at
"""


@dataclass(frozen=True)
class Missed:
    week: date
    question: str  # masked when it was stored


async def unanswered(engine: AsyncEngine, since: date) -> list[Missed]:
    async with engine.connect() as connection:
        found = await connection.execute(text(UNANSWERED), {"since": since})
        return [Missed(**row) for row in found.mappings()]
