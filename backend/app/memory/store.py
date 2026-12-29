"""What the chat remembers (C14): the last four exchanges and a rolling summary, in Redis for 2 h.

When Redis is down there is simply no memory. Reloading from the message log arrives with it (5.2).
"""

import asyncio
import json
import logging
from dataclasses import asdict, dataclass

from redis.exceptions import RedisError

from app.llm_gateway.public import ChatMessage, complete, load_prompt
from app.shared.public import AppError, get_redis, mask

# DESIGN section 13.
KEPT_TURNS = 4
SUMMARY_EVERY = 4
TTL_SECONDS = 2 * 60 * 60
REDIS_TIMEOUT_SECONDS = 0.2
REDIS_FAILURES = (RedisError, TimeoutError, OSError)

log = logging.getLogger("askiitj.memory")


@dataclass(frozen=True)
class Turn:
    """One question of the student and the answer given."""

    question: str
    answer: str


@dataclass(frozen=True)
class Memory:
    """What is remembered of a conversation; empty when new, expired or unreachable."""

    turns: list[Turn]
    summary: str


# The recent exchanges and the summary of a conversation.
async def load(conversation_id: str) -> Memory:
    try:
        async with asyncio.timeout(REDIS_TIMEOUT_SECONDS):
            redis = get_redis()
            stored = await redis.lrange(f"mem:{conversation_id}", 0, -1)
            summary = await redis.get(f"mem:{conversation_id}:summary")
    except REDIS_FAILURES:
        log.warning("chat memory unreachable")
        return Memory([], "")
    return Memory([Turn(**json.loads(item)) for item in stored], summary or "")


# Add one exchange and return how many there have been, or None when it could not be stored.
async def store_turn(conversation_id: str, turn: Turn) -> int | None:
    turns, counted = f"mem:{conversation_id}", f"mem:{conversation_id}:count"
    try:
        async with asyncio.timeout(REDIS_TIMEOUT_SECONDS):
            redis = get_redis()
            await redis.rpush(turns, json.dumps(asdict(turn), ensure_ascii=False))
            await redis.ltrim(turns, -KEPT_TURNS, -1)
            count = await redis.incr(counted)
            for key in (turns, counted, f"mem:{conversation_id}:summary"):
                await redis.expire(key, TTL_SECONDS)
    except REDIS_FAILURES:
        log.warning("chat memory unreachable")
        return None
    return count


# The new summary, or None when the model cannot write one (the old one then stays).
async def summarise(previous: str, turns: list[Turn]) -> str | None:
    said = "\n".join(f"Student: {turn.question}\nAssistant: {turn.answer}" for turn in turns)
    prompt = load_prompt("summary", "summary", 1)
    message = ChatMessage(role="user", content=prompt.render(summary=previous, turns=said))
    try:
        reply = await complete(
            [message], tier="small", prompt_name="summary", prompt_version="v1", max_tokens=300
        )
    except AppError:
        return None
    return reply.text.strip() or None


# Remember one exchange, with personal data masked, and renew the summary every few exchanges.
async def append(conversation_id: str, question: str, answer: str) -> None:
    count = await store_turn(conversation_id, Turn(mask(question), mask(answer)))
    if not count or count % SUMMARY_EVERY:
        return
    memory = await load(conversation_id)
    summary = await summarise(memory.summary, memory.turns)
    if summary:
        await keep_summary(conversation_id, mask(summary))


# Store the summary, or drop it (an empty one) when the student changes the subject.
async def keep_summary(conversation_id: str, summary: str) -> None:
    try:
        async with asyncio.timeout(REDIS_TIMEOUT_SECONDS):
            key = f"mem:{conversation_id}:summary"
            await get_redis().set(key, summary, ex=TTL_SECONDS)
    except REDIS_FAILURES:
        log.warning("chat memory unreachable")
