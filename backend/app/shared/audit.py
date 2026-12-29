"""The audit log: who changed what. Append only (DESIGN section 9.1)."""

import json
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

ADD = """
    insert into audit_log (actor, action, target, after)
    values (:actor, :action, :target, cast(:after as jsonb))
"""


# Write one entry on the caller's connection, so it is saved together with the change itself.
async def record_audit(
    connection: AsyncConnection, actor: str, action: str, target: str, after: dict
) -> None:
    values = {"actor": actor, "action": action, "target": target, "after": json.dumps(after)}
    await connection.execute(text(ADD), values)


# Remove entries older than `before`; returns how many.
async def purge_audit(connection: AsyncConnection, before: datetime) -> int:
    statement = text("delete from audit_log where at < :before")
    result = await connection.execute(statement, {"before": before})
    return result.rowcount
