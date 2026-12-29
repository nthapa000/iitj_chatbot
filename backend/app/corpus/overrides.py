"""The kill switch and the pin: what an admin decides about a document (FR12).

Rows are never deleted: retiring changes the status, and every decision is written down.
"""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app.corpus.lists import forget_retired_lists
from app.shared.public import record_audit

EXISTS = "select 1 from documents where doc_id = :doc_id"
# The document's own versions and every stored copy of their text, so none takes their place.
RETIRE = """
    update document_versions set status = 'retired'
    where doc_id = :doc_id
       or text_sha256 in (select text_sha256 from document_versions
                          where doc_id = :doc_id and text_sha256 is not null)
    returning version_id
"""
SAVE = """
    insert into retire_overrides (doc_id, action, by_admin, reason)
    values (:doc_id, :action, :by_admin, :reason)
"""


# Store one decision; a document that does not exist is an error, not a silent nothing.
async def save_decision(connection: AsyncConnection, values: dict) -> None:
    if (await connection.execute(text(EXISTS), values)).first() is None:
        raise LookupError(f"unknown document {values['doc_id']}")
    await connection.execute(text(SAVE), values)


# Take a document out of use; returns the versions retired (the caller empties the index).
async def retire_document(
    engine: AsyncEngine, doc_id: str, by_admin: str, reason: str
) -> list[str]:
    values = {"doc_id": doc_id, "action": "retire", "by_admin": by_admin, "reason": reason}
    async with engine.begin() as connection:
        await save_decision(connection, values)
        versions = sorted((await connection.execute(text(RETIRE), values)).scalars())
        await forget_retired_lists(connection, doc_id)
        await record_audit(
            connection, by_admin, "retire", doc_id, {"reason": reason, "versions": versions}
        )
    return versions


# Mark a document as one that should come first (search reads pins from PR 4.1).
async def pin_document(engine: AsyncEngine, doc_id: str, by_admin: str, reason: str) -> None:
    values = {"doc_id": doc_id, "action": "pin", "by_admin": by_admin, "reason": reason}
    async with engine.begin() as connection:
        await save_decision(connection, values)
        await record_audit(connection, by_admin, "pin", doc_id, {"reason": reason})
