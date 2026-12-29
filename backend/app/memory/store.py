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
            async with get_redis().pipeline(transaction=True) as pipe:
                pipe.lrange(f"mem:{conversation_id}", 0, -1)
                pipe.get(f"mem:{conversation_id}:summary")
                stored, summary = await pipe.execute()
        turns = [Turn(**json.loads(item)) for item in stored]
    except (*REDIS_FAILURES, ValueError, TypeError):  # unreachable, or not what we stored
        log.warning("chat memory unreadable")
        return Memory([], "")
    return Memory(turns, summary or "")


# Every key that holds words of a conversation.
def keys_of(conversation_id: str) -> tuple[str, str, str]:
    key = f"mem:{conversation_id}"
    return key, f"{key}:summary", f"{key}:count"


# Run after every write: an answer or a summary may finish after its conversation was deleted.
async def drop_if_forgotten(conversation_id: str) -> bool:
    if not await get_redis().exists(f"mem:{conversation_id}:gone"):
        return False
    await get_redis().delete(*keys_of(conversation_id))
    return True


# Add one exchange and return how many there have been, or None when it was not kept.
async def store_turn(conversation_id: str, turn: Turn) -> int | None:
    turns, counted = f"mem:{conversation_id}", f"mem:{conversation_id}:count"
    try:
        # One transaction: a slow Redis can never leave a key that does not expire.
        async with asyncio.timeout(REDIS_TIMEOUT_SECONDS):
            async with get_redis().pipeline(transaction=True) as pipe:
                pipe.rpush(turns, json.dumps(asdict(turn), ensure_ascii=False))
                pipe.ltrim(turns, -KEPT_TURNS, -1)
                pipe.incr(counted)
                for key in (turns, counted, f"mem:{conversation_id}:summary"):
                    pipe.expire(key, TTL_SECONDS)
                count = (await pipe.execute())[2]
            if await drop_if_forgotten(conversation_id):
                return None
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
async def append(
    conversation_id: str, question: str, answer: str, may_summarise: bool = True
) -> None:
    count = await store_turn(conversation_id, Turn(mask(question), mask(answer)))
    if not count or count % SUMMARY_EVERY or not may_summarise:
        return
    memory = await load(conversation_id)
    if not memory.turns:
        return
    summary = await summarise(memory.summary, memory.turns)
    if summary:
        await keep_summary(conversation_id, mask(summary))


# Store the summary, or drop it (an empty one) when the student changes the subject.
async def keep_summary(conversation_id: str, summary: str) -> None:
    try:
        async with asyncio.timeout(REDIS_TIMEOUT_SECONDS):
            key = f"mem:{conversation_id}:summary"
            await get_redis().set(key, summary, ex=TTL_SECONDS)
            await drop_if_forgotten(conversation_id)
    except REDIS_FAILURES:
        log.warning("chat memory unreachable")


# Drop everything remembered of conversations the student deleted, and mark them as gone for as
# long as a late write could still arrive. One round trip, however many there are.
async def forget_many(conversation_ids: list[str]) -> None:
    if not conversation_ids:
        return
    try:
        async with asyncio.timeout(REDIS_TIMEOUT_SECONDS):
            async with get_redis().pipeline(transaction=True) as pipe:
                for conversation_id in conversation_ids:
                    pipe.set(f"mem:{conversation_id}:gone", "1", ex=TTL_SECONDS)
                    pipe.delete(*keys_of(conversation_id))
                await pipe.execute()
    except REDIS_FAILURES:
        log.warning("chat memory unreachable")  # it expires within two hours anyway


async def forget(conversation_id: str) -> None:
    await forget_many([conversation_id])
