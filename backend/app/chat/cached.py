"""Which answers and searches may be used again, and for whom (C13, D-097).

A key holds everything that could change what is cached: the question, the reply language, the
cohort, the state of the index, the models, the prompt and the day. Only a checked answer to a
first question with nothing personal in it is kept, and it is given again only while every passage
it was written from is still current.
"""

import asyncio
import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from app.cache.public import (
    cache_key,
    entities_of,
    find_similar,
    normalised,
    read,
    save_similar,
    write,
)
from app.config import Settings
from app.corpus.public import Context, RuleSet, RulesNotLoadedError, get_contexts
from app.llm_gateway.public import embed
from app.memory.public import Memory
from app.retrieval.public import Cohort, live_state, rules_for
from app.shared.public import AppError, today
from app.understanding.public import Understood

CONTEXT_MAX_TOKENS = 1200  # DESIGN section 13, small to big
TIMEOUT_SECONDS = 1.0  # a cache that is slower than this is not worth waiting for
PROMPT_VERSION = "answer.v1"
# "I have 60% attendance": the student's own numbers make the answer theirs.
FIRST_PERSON = re.compile(r"\b(i|i'm|my|me|mine|mera|meri|mujhe|main)\b|मेरा|मेरी|मुझे", re.I)
FAILURES = (SQLAlchemyError, OSError, AppError, RulesNotLoadedError)

log = logging.getLogger("askiitj.cache")
Search = Callable[[str, Cohort], Awaitable[tuple[list[Context], RuleSet | None, bool]]]


@dataclass(frozen=True)
class Asked:
    """What one cached answer is for."""

    question: str  # normalised
    scope: str  # everything but the question
    key: str


@dataclass(frozen=True)
class Hit:
    """An answer given before, with the passages it was written from."""

    kind: str  # exact or semantic
    passages: list[Context]
    text: str
    cited: list[int]


# The state of the live index; None, so nothing is cached, when it cannot be told.
async def state_of(engine: AsyncEngine) -> str | None:
    try:
        async with asyncio.timeout(TIMEOUT_SECONDS):
            return await live_state(engine)
    except (SQLAlchemyError, OSError):
        return None


# A follow-up leans on what one student said, and a masked or own number makes a question theirs.
def shareable(message: str, memory: Memory) -> bool:
    personal = FIRST_PERSON.search(message) and re.search(r"\d", message)
    return not memory.turns and not memory.summary and "[" not in message and not personal


async def question_for(
    engine: AsyncEngine, message: str, memory: Memory, understood: Understood, lang: str
) -> Asked | None:
    if not shareable(message, memory) or (state := await state_of(engine)) is None:
        return None
    cohort = "|".join(map(str, asdict(understood.cohort).values()))
    scope = cache_key(
        "scope",
        lang=lang,
        cohort=cohort,
        state=state,
        model=Settings().llm_model,
        prompt=PROMPT_VERSION,
        day=str(today()),  # rules start on a day, and notices close on one
    )
    question = normalised(understood.standalone)
    return Asked(question, scope, cache_key("exact", question=question, scope=scope))


# The passages of these chunks, only when every one of them may still be shown.
async def passages_of(engine: AsyncEngine, chunk_ids: list[str]) -> list[Context] | None:
    wanted = [UUID(chunk_id) for chunk_id in chunk_ids]
    try:
        found = await get_contexts(engine, wanted, CONTEXT_MAX_TOKENS)
    except FAILURES:
        return None
    return found if [passage.chunk_id for passage in found] == wanted else None


# The answer to a question that means the same, when the semantic cache is on.
async def similar(engine: AsyncEngine, asked: Asked) -> dict | None:
    settings = Settings()
    if not settings.semcache_enabled:
        return None
    try:
        (vector,) = await embed([asked.question])
        words = entities_of(asked.question)
        threshold = settings.semcache_threshold
        return await find_similar(engine, vector, threshold, scope=asked.scope, entities=words)
    except FAILURES as error:
        log.warning("semantic cache unreadable", extra={"error_type": type(error).__name__})
        return None


async def recall(engine: AsyncEngine, asked: Asked) -> Hit | None:
    kind, payload = "exact", await read(asked.key)
    if payload is None:
        kind, payload = "semantic", await similar(engine, asked)
    if payload is None or not (passages := await passages_of(engine, payload["chunks"])):
        return None
    return Hit(kind, passages, payload["text"], payload["cited"])


# Keep a checked answer under its key, and by its meaning when that cache is on.
async def keep(
    engine: AsyncEngine, asked: Asked, passages: list[Context], text: str, cited: list[int]
) -> None:
    chunks = [str(passage.chunk_id) for passage in passages]
    payload = {"chunks": chunks, "text": text, "cited": cited}
    await write(asked.key, payload)
    if not Settings().semcache_enabled:
        return
    try:
        (vector,) = await embed([asked.question])
        words = entities_of(asked.question)
        await save_similar(engine, asked.key, vector, payload, scope=asked.scope, entities=words)
    except FAILURES as error:
        log.warning("semantic cache not written", extra={"error_type": type(error).__name__})


async def search_key(engine: AsyncEngine, question: str, cohort: Cohort) -> str | None:
    state = await state_of(engine)
    if state is None:
        return None
    settings = Settings()
    return cache_key(
        "ret",
        question=normalised(question),
        cohort="|".join(map(str, asdict(cohort).values())),
        state=state,
        models=f"{settings.embed_model}|{settings.rerank_model}",
        day=str(today()),
    )


# `search`, but its passages are reused while the index stays as it is.
async def passages_for(
    engine: AsyncEngine, question: str, cohort: Cohort, search: Search
) -> tuple[list[Context], RuleSet | None, bool]:
    key = await search_key(engine, question, cohort)
    if key and (stored := await read(key)):
        passages = await passages_of(engine, stored["chunks"])
        if passages:
            try:
                return passages, await rules_for(engine, cohort), False
            except FAILURES:
                pass
    passages, rules, degraded = await search(question, cohort)
    if key and passages and not degraded:
        await write(key, {"chunks": [str(passage.chunk_id) for passage in passages]})
    return passages, rules, degraded
