"""A student's own conversations and their feedback (FR7, FR9).

Every statement names the student, so another's conversation is simply not there.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app.chat.log import USER_LOCK
from app.shared.public import mask

TITLE_CHARS = 80
# Newest first; the page after a conversation starts below its (time, id).
LIST = """
    select c.conversation_id, c.created_at,
           (select left(m.text_masked, :title_chars) from messages m
            where m.conversation_id = c.conversation_id and m.role = 'user'
            order by m.created_at limit 1) as title
    from conversations c
    where c.user_id = :user_id and c.deleted_at is null
      and (cast(:before_at as timestamptz) is null
           or (c.created_at, c.conversation_id) < (cast(:before_at as timestamptz), :before_id))
    order by c.created_at desc, c.conversation_id desc
    limit :count
"""
OWNED = """
    select 1 from conversations
    where conversation_id = :id and user_id = :user_id and deleted_at is null
"""
MESSAGES = """
    select message_id, role, text_masked, status, verified, created_at from messages
    where conversation_id = :id order by created_at, message_id
"""
CITATIONS = """
    select message_id, n, cast(chunk_id as text) as chunk_id, cited from citations
    where message_id = any(cast(:ids as text[])) order by message_id, n
"""
# The row stays, marked, so that the id is never used again; the words go.
CLOSE = """
    update conversations set deleted_at = now(), title = null, summary = null
    where conversation_id = :id and user_id = :user_id and deleted_at is null
    returning conversation_id
"""
# Everything of one student, in a few statements however much there is. A rating is deleted by
# its owner: it may outlive the answer it was given to.
THEIRS = "select conversation_id from conversations where user_id = :user_id"
ERASE_ALL = [
    f"""delete from feedback where user_id = :user_id or message_id in
        (select message_id from messages where conversation_id in ({THEIRS}))""",
    f"""delete from citations where message_id in
        (select message_id from messages where conversation_id in ({THEIRS}))""",
    f"delete from messages where conversation_id in ({THEIRS})",
]
CLOSE_ALL = """
    update conversations
    set deleted_at = coalesce(deleted_at, now()), title = null, summary = null
    where user_id = :user_id
    returning conversation_id
"""
# Marks the account as deleted, so that a late write of the log is turned away (chat.log).
LEAVE_MARK = """
    insert into conversations (conversation_id, user_id, deleted_at)
    values ('gone:' || :user_id, :user_id, now())
    on conflict (conversation_id) do nothing
"""
ERASE = [
    """delete from feedback where message_id in
       (select message_id from messages where conversation_id = :id)""",
    """delete from citations where message_id in
       (select message_id from messages where conversation_id = :id)""",
    "delete from messages where conversation_id = :id",
]
# The lock makes a thumb and a delete take turns: after a delete there is no answer to rate.
ANSWERED = """
    select 1 from messages m join conversations c on c.conversation_id = m.conversation_id
    where m.message_id = :id and m.role = 'assistant' and c.user_id = :user_id
      and c.deleted_at is null
    for share of c
"""
KEEP_FEEDBACK = """
    insert into feedback
        (feedback_id, message_id, user_id, rating, reason, comment, review_status)
    values (:feedback_id, :message_id, :user_id, :rating, :reason, :comment, :review_status)
    on conflict (message_id) do update set
        rating = excluded.rating, reason = excluded.reason, comment = excluded.comment,
        review_status = excluded.review_status, created_at = now()
"""


@dataclass(frozen=True)
class Feedback:
    answer_id: str
    rating: int
    reason: str | None = None
    comment: str | None = None


async def rows(connection: AsyncConnection, statement: str, values: dict) -> list[dict]:
    return [dict(row) for row in (await connection.execute(text(statement), values)).mappings()]


# Up to `count` conversations after `before`, a (created_at, conversation_id) pair.
async def conversations(
    engine: AsyncEngine, user_id: str, count: int, before: tuple | None
) -> list[dict]:
    before_at, before_id = before or (None, None)
    values = {"user_id": user_id, "count": count, "title_chars": TITLE_CHARS}
    values |= {"before_at": before_at, "before_id": before_id}
    async with engine.connect() as connection:
        return await rows(connection, LIST, values)


# The messages of the student's conversation, each with its citations; None when it is not theirs.
async def messages(engine: AsyncEngine, user_id: str, conversation_id: str) -> list[dict] | None:
    async with engine.connect() as connection:
        owned = {"id": conversation_id, "user_id": user_id}
        if await connection.scalar(text(OWNED), owned) is None:
            return None
        found = await rows(connection, MESSAGES, {"id": conversation_id})
        wanted = {"ids": [message["message_id"] for message in found]}
        cited = await rows(connection, CITATIONS, wanted)
    for message in found:
        message["citations"] = [c for c in cited if c["message_id"] == message["message_id"]]
    return found


# Delete the student's conversation; False when it is not theirs or already gone.
async def delete(engine: AsyncEngine, user_id: str, conversation_id: str) -> bool:
    async with engine.begin() as connection:
        owned = {"id": conversation_id, "user_id": user_id}
        if await connection.scalar(text(CLOSE), owned) is None:
            return False
        for statement in ERASE:
            await connection.execute(text(statement), {"id": conversation_id})
    return True


# Delete everything of the student; returns the conversations, so that memory can forget them.
async def delete_all(engine: AsyncEngine, user_id: str) -> list[str]:
    values = {"user_id": user_id}
    async with engine.begin() as connection:
        # The log takes the same lock, so no write of this student runs alongside.
        await connection.execute(text(USER_LOCK), values)
        for statement in ERASE_ALL:
            await connection.execute(text(statement), values)
        found = list(await connection.scalars(text(CLOSE_ALL), values))
        await connection.execute(text(LEAVE_MARK), values)
    return found


# Keep a thumb on one of the student's answers; False when the answer is not theirs.
async def keep_feedback(engine: AsyncEngine, user_id: str, given: Feedback) -> bool:
    async with engine.begin() as connection:
        mine = {"id": given.answer_id, "user_id": user_id}
        if await connection.scalar(text(ANSWERED), mine) is None:
            return False
        values = {
            "feedback_id": f"fb_{uuid.uuid4().hex}",
            "message_id": given.answer_id,
            "user_id": user_id,
            "rating": given.rating,
            "reason": given.reason,
            "comment": mask(given.comment) if given.comment else None,
            "review_status": "open" if given.rating < 0 else None,  # a thumbs down is reviewed
        }
        await connection.execute(text(KEEP_FEEDBACK), values)
    return True
