"""How long the message log and the feedback are kept (DESIGN section 17, PR 8.3.1)."""

from datetime import datetime, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

MESSAGES_KEPT = timedelta(days=180)
FEEDBACK_KEPT = timedelta(days=2 * 365)  # it becomes eval cases

# In this order: citations name their message, and a conversation goes once it has none left.
PURGE = {
    "citations": """delete from citations where message_id in
        (select message_id from messages where created_at < :messages_before)""",
    "messages": "delete from messages where created_at < :messages_before",
    "conversations": """delete from conversations c where c.created_at < :messages_before
        and not exists (select 1 from messages m where m.conversation_id = c.conversation_id)""",
    "feedback": "delete from feedback where created_at < :feedback_before",
}


# Remove what has passed its time at the moment `at`; returns the rows removed by table.
async def purge_answers(engine: AsyncEngine, at: datetime) -> dict[str, int]:
    times = {"messages_before": at - MESSAGES_KEPT, "feedback_before": at - FEEDBACK_KEPT}
    removed = {}
    async with engine.begin() as connection:
        for table, statement in PURGE.items():
            removed[table] = (await connection.execute(text(statement), times)).rowcount
    return removed
