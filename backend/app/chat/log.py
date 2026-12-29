"""The message log: what was asked and answered, and what made the answer (AGENTS 3c, G7).

Only masked text is stored. `conversations`, `messages` and `citations` belong to `chat`.
"""

import asyncio
import json
import logging
from dataclasses import dataclass, field

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app.memory.public import Turn
from app.retrieval.public import live_build
from app.shared.public import mask

LOG_TIMEOUT_SECONDS = 3.0
KEPT_TURNS = 4  # as many as the memory keeps

logger = logging.getLogger("askiitj.chat")

# A conversation begun as a guest becomes the student's who goes on with it; an owner stays. A
# deleted one says so, and takes no more messages.
ADD_CONVERSATION = """
    insert into conversations (conversation_id, user_id) values (:id, :user_id)
    on conflict (conversation_id)
    do update set user_id = coalesce(conversations.user_id, excluded.user_id)
    returning deleted_at
"""
# Held by each write for a student and by the deletion of their account, until it commits.
USER_LOCK = "select pg_advisory_xact_lock(hashtext(:user_id))"
ACCOUNT_DELETED = "select 1 from conversations where conversation_id = 'gone:' || :user_id"
# No user id is "deleted", so a deleted conversation is nobody's.
OWNER = """
    select case when deleted_at is null then user_id else 'deleted' end
    from conversations where conversation_id = :id
"""
ADD_MESSAGE = """
    insert into messages (message_id, conversation_id, role, text_masked, rewritten, intent, lang,
                          cohort_used, status, verified, index_version, prompt_version, model,
                          latency_ms, tokens, cost_usd, draft_masked, cache, degrade_level)
    values (:message_id, :conversation_id, :role, :text_masked, :rewritten, :intent, :lang,
            cast(:cohort_used as jsonb), :status, :verified, :index_version, :prompt_version,
            :model, cast(:latency_ms as jsonb), cast(:tokens as jsonb), :cost_usd, :draft_masked,
            :cache, :degrade_level)
"""
ADD_CITATION = """
    insert into citations (message_id, n, chunk_id, cited)
    values (:message_id, :n, :chunk_id, :cited)
"""
# The last exchanges a follow-up can lean on, newest first.
RECENT = """
    select q.text_masked as question, a.text_masked as answer
    from messages a join messages q on q.message_id = a.message_id || '_q'
    where a.conversation_id = :id and a.role = 'assistant'
      and a.intent not in
          ('chit_chat', 'personal', 'off_topic', 'injection', 'distress', 'abuse', 'list_lookup')
    order by a.created_at desc limit :kept
"""
EXCHANGE = """
    select q.rewritten as question, a.text_masked as answer, a.status, a.index_version,
           a.cohort_used
    from messages a join messages q on q.message_id = a.message_id || '_q'
    where a.message_id = :id
"""
PASSAGES = "select cast(chunk_id as text) from citations where message_id = :id order by n"


@dataclass(frozen=True)
class Exchange:
    """One question and its answer, with what they were made of."""

    conversation_id: str
    answer_id: str
    question: str
    standalone: str
    answer: str
    intent: str
    lang: str
    status: str
    cohort: dict
    passages: list[tuple[int, str, bool]] = field(default_factory=list)  # number, chunk, cited
    model: str | None = None
    prompt_version: str | None = None
    tokens: dict = field(default_factory=dict)
    cost_usd: float = 0.0
    latency_ms: dict = field(default_factory=dict)
    verified: bool = False
    draft: str | None = None  # the model's text when it was withheld
    user_id: str | None = None  # None for a guest
    cache: str | None = None  # exact or semantic, when the answer was given before
    degrade_level: int = 0


# The two rows of an exchange: the question is `<answer id>_q`.
def message_rows(exchange: Exchange, index_version: str | None) -> list[dict]:
    shared = {
        "conversation_id": exchange.conversation_id,
        "intent": exchange.intent,
        "lang": exchange.lang,
        "cohort_used": json.dumps(exchange.cohort),
    }
    empty = dict.fromkeys(
        ("rewritten", "status", "verified", "index_version", "prompt_version", "model")
    ) | dict.fromkeys(
        ("latency_ms", "tokens", "cost_usd", "draft_masked", "cache", "degrade_level")
    )
    question = shared | empty | {
        "message_id": f"{exchange.answer_id}_q",
        "role": "user",
        "text_masked": mask(exchange.question),
        "rewritten": mask(exchange.standalone),
    }  # fmt: skip
    answer = shared | empty | {
        "message_id": exchange.answer_id,
        "role": "assistant",
        "text_masked": mask(exchange.answer),
        "status": exchange.status,
        "verified": exchange.verified,
        "draft_masked": mask(exchange.draft) if exchange.draft else None,
        "index_version": index_version,
        "prompt_version": exchange.prompt_version,
        "model": exchange.model,
        "latency_ms": json.dumps(exchange.latency_ms),
        "tokens": json.dumps(exchange.tokens),
        "cost_usd": exchange.cost_usd,
        "cache": exchange.cache,
        "degrade_level": exchange.degrade_level,
    }  # fmt: skip
    return [question, answer]


async def account_deleted(connection: AsyncConnection, user_id: str) -> bool:
    values = {"user_id": user_id}
    await connection.execute(text(USER_LOCK), values)
    return await connection.scalar(text(ACCOUNT_DELETED), values) is not None


async def insert(engine: AsyncEngine, exchange: Exchange, index_version: str | None) -> None:
    citations = [
        {"message_id": exchange.answer_id, "n": n, "chunk_id": chunk, "cited": cited}
        for n, chunk, cited in exchange.passages
    ]
    async with engine.begin() as connection:
        if exchange.user_id and await account_deleted(connection, exchange.user_id):
            return
        owned = {"id": exchange.conversation_id, "user_id": exchange.user_id}
        if await connection.scalar(text(ADD_CONVERSATION), owned) is not None:
            return
        await connection.execute(text(ADD_MESSAGE), message_rows(exchange, index_version))
        if citations:
            await connection.execute(text(ADD_CITATION), citations)


# The student a conversation belongs to; None for a guest's or an unknown one.
async def owner_of(engine: AsyncEngine, conversation_id: str) -> str | None:
    async with engine.connect() as connection:
        return await connection.scalar(text(OWNER), {"id": conversation_id})


# Log an exchange. A log that cannot be written must not cost the student anything.
async def write(engine: AsyncEngine, exchange: Exchange) -> None:
    try:
        async with asyncio.timeout(LOG_TIMEOUT_SECONDS):
            await insert(engine, exchange, await live_build(engine))
    except Exception as error:
        logger.error("exchange not logged", extra={"error_type": type(error).__name__})


# The last exchanges of a conversation, oldest first; none when the log cannot be read.
async def recent_turns(engine: AsyncEngine, conversation_id: str) -> list[Turn]:
    try:
        async with asyncio.timeout(LOG_TIMEOUT_SECONDS), engine.connect() as connection:
            wanted = {"id": conversation_id, "kept": KEPT_TURNS}
            rows = (await connection.execute(text(RECENT), wanted)).all()
    except Exception as error:
        logger.warning("conversation not read back", extra={"error_type": type(error).__name__})
        return []
    return [Turn(row.question, row.answer) for row in reversed(rows)]


# A logged exchange and the chunks it was written from, or None for an unknown answer id.
async def read(engine: AsyncEngine, answer_id: str) -> tuple[dict, list[str]] | None:
    async with engine.connect() as connection:
        row = (await connection.execute(text(EXCHANGE), {"id": answer_id})).mappings().first()
        if row is None:
            return None
        chunks = await connection.execute(text(PASSAGES), {"id": answer_id})
        return dict(row), list(chunks.scalars())
