"""One question, from the message to what the student is told (DESIGN flow F2, p19).

`prepare` does everything before the answer is written, so that a failure there is a normal error
response; `finish` writes the answer while the stream is open.
"""

import asyncio
import logging
import re
import secrets
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, replace
from functools import partial

from sqlalchemy.exc import ProgrammingError, SQLAlchemyError

from app.chat import cached, degrade
from app.chat import log as message_log
from app.chat.log import Exchange
from app.chat.replies import Prepared, Reply, citation, not_found, source_of, without_search
from app.config import Settings
from app.corpus.public import Context, RuleSet, RulesNotLoadedError, get_contexts
from app.generation.public import (
    build_messages,
    contact_of,
    known_facts,
    say,
    search_only,
    student_line,
    write_answer,
)
from app.guardrails.public import Guarded, guard_input
from app.memory.public import Memory, Turn, append, keep_summary, load
from app.retrieval.public import Cohort, rerank, search
from app.shared.public import AppError, ErrorCode, get_engine, span, today
from app.understanding.public import Understood, lang_of, understand

# Embedding, search and rerank together; each model call has its own shorter limit.
SEARCH_TIMEOUT_SECONDS = 12
# The shape of the ids issued here: long enough that nobody can guess another student's.
SERVER_ID = re.compile(r"c_[A-Za-z0-9_-]{32}")
LANGUAGES = {"en": "English", "hi": "Hindi", "hi-Latn": "Hinglish"}
# Exchanges a follow-up cannot lean on.
NOT_REMEMBERED = ("chit_chat", "personal", "off_topic")
# What a student in trouble wrote is not stored; of a list lookup, only that it was one.
NOT_KEPT = "[not kept]"
STORED_AS = {"distress": NOT_KEPT, "abuse": NOT_KEPT, "list_lookup": "[list lookup]"}

log = logging.getLogger("askiitj.chat")


# Search, rerank and read around the best passages. No passages means not found. The last value
# says that a part of the search could not run.
async def find_passages(
    question: str, cohort: Cohort, narrow: bool = False
) -> tuple[list[Context], RuleSet | None, bool]:
    engine, settings = get_engine(), Settings()
    fewer = {"limit": degrade.NARROW_CANDIDATES} if narrow else {}
    try:
        # A stalled database must not hold the student: a TimeoutError is an OSError, below.
        async with asyncio.timeout(SEARCH_TIMEOUT_SECONDS):
            with span("search"):
                found = await search(engine, question, cohort, settings.embed_model, **fewer)
            chosen = await rerank(engine, question, found.hits, settings)
            ids = [item.hit.chunk_id for item in chosen.passages]
            contexts = await get_contexts(engine, ids, cached.CONTEXT_MAX_TOKENS) if ids else []
    except (ProgrammingError, RulesNotLoadedError) as error:
        # A database without the tables or the rules holds nothing that could be quoted.
        log.error("search index not ready", extra={"error_type": type(error).__name__})
        return [], None, False
    except (SQLAlchemyError, OSError) as error:
        log.error("database unreachable", extra={"error_type": type(error).__name__})
        message = "The documents cannot be searched just now. Please try again in a moment."
        raise AppError(ErrorCode.UPSTREAM_UNAVAILABLE, message) from error
    return contexts, found.rules, found.degraded or chosen.degraded


# The id the client gave when it is one of ours, else a new one.
def conversation_of(given: str | None) -> str:
    if given and SERVER_ID.fullmatch(given):
        return given
    return f"c_{secrets.token_urlsafe(24)}"


async def recent_turns(conversation_id: str) -> list[Turn]:
    return await message_log.recent_turns(get_engine(), conversation_id)


async def record_exchange(exchange: Exchange) -> None:
    await message_log.write(get_engine(), exchange)


# What was said before: from Redis, or from the log once Redis has forgotten it.
async def memory_of(conversation: str, given: str | None) -> Memory:
    memory = await load(conversation)
    if memory.turns or conversation != given:  # a new conversation has no log
        return memory
    return Memory(await recent_turns(conversation), memory.summary)


def elapsed_ms(started: float) -> int:
    return int((time.monotonic() - started) * 1000)


# Time one stage of an answer, for the message log, and trace it.
@contextmanager
def stage(stages: dict, name: str) -> Iterator[None]:
    started = time.monotonic()
    with span(name):
        yield
    stages[name] = elapsed_ms(started)


# What the student wrote decides; the language of the screen settles an English question.
def reply_language(written: str, screen: str | None) -> str:
    return written if written != "en" else screen or "en"


# The fixed reply to a message the input guard stopped: no search and no model (C12).
def stopped(conversation: str, guarded: Guarded, screen: str | None, cohort: Cohort) -> Prepared:
    written = lang_of(guarded.text)
    lang = reply_language(written, screen)
    if guarded.signal == "injection":
        reply = Reply("blocked", say("blocked", lang))
    else:
        counsellor, students = contact_of("counselling"), contact_of("students")
        words = say(guarded.signal, lang, counsellor=counsellor["email"], office=students["email"])
        reply = Reply("answered", words, office=counsellor)
    understood = Understood(guarded.text, written, "off_topic", cohort)
    known = (conversation, guarded.text, understood, lang)
    return Prepared(*known, reply=reply, signal=guarded.signal)


# Understand the message and, when it needs an answer, find the passages and build the prompt.
# `memory` replaces the stored one; the eval suite passes a dialogue of its own.
async def prepare(
    message: str,
    conversation_id: str | None,
    lang: str | None,
    cohort: Cohort,
    memory: Memory | None = None,
) -> Prepared:
    started = time.monotonic()
    conversation = conversation_of(conversation_id)
    with span("guard.input"):
        guarded = guard_input(message)
    if guarded.signal:
        return stopped(conversation, guarded, lang, cohort)
    message = guarded.text
    kept = memory is None  # a dialogue passed in is never written back
    if kept:
        memory = await memory_of(conversation, conversation_id)
    level = await degrade.current_level() if kept else 0  # an eval measures the full service
    stages = {}
    given_up = {
        "quick": level >= degrade.SKIP_REWRITE,
        "no_model": level >= degrade.SEARCH_ONLY,
    }
    with stage(stages, "understand"):
        understood = await understand(message, memory.turns, memory.summary, cohort, **given_up)
    lang = reply_language(understood.lang, lang)
    summary = "" if understood.new_topic else memory.summary
    if understood.new_topic and kept:
        await keep_summary(conversation, "")
    known = (conversation, message, understood, lang)
    so_far = {"level": level, "stages": stages}
    if reply := without_search(understood, lang):
        return Prepared(*known, reply=reply, prepare_ms=elapsed_ms(started), **so_far)
    asked, narrow = None, level >= degrade.NARROW
    with stage(stages, "cache"):
        if kept:  # an eval asks afresh every time
            asked = await cached.question_for(get_engine(), message, memory, understood, lang)
        hit = await cached.recall(get_engine(), asked, narrow) if asked else None
    if hit:
        return given_before(known, hit, elapsed_ms(started), so_far)
    return await searched(known, summary, asked, kept, started, so_far)


# Find the passages and build the prompt; with none, the answer is that there is no answer.
async def searched(
    known: tuple,
    summary: str,
    asked: cached.Asked | None,
    kept: bool,
    started: float,
    so_far: dict,
) -> Prepared:
    _, _, understood, lang = known
    narrow = so_far["level"] >= degrade.NARROW
    search_of = (understood.standalone, understood.cohort)
    find = partial(find_passages, narrow=True) if narrow else find_passages
    with stage(so_far["stages"], "retrieve"):
        if kept:
            found = await cached.passages_for(get_engine(), *search_of, find, narrow)
        else:
            found = await find(*search_of)
    passages, rules, degraded = found
    made = {"prepare_ms": elapsed_ms(started), "degraded": degraded, **so_far}
    if not passages:
        return Prepared(*known, reply=not_found(understood, lang), **made)
    student = f"{student_line(understood.cohort, rules, today())}\nReply in: {LANGUAGES[lang]}"
    if narrow:
        student += "\nKeep the answer under 60 words."
    with span("prompt", passages=len(passages)):
        messages = build_messages(understood.standalone, student, summary, passages)
    given = "\n".join(known_facts(understood.cohort, rules))
    return Prepared(*known, passages, messages, given=given, asked=asked, **made)


# An answer given before: the same words and sources, and no model is asked.
def given_before(known: tuple, hit: cached.Hit, prepare_ms: int, so_far: dict) -> Prepared:
    citations = [citation(n, hit.passages[n - 1]) for n in hit.cited]
    reply = Reply("answered", hit.text, citations, verified=True)
    made = {"reply": reply, "prepare_ms": prepare_ms, "cache": hit.kind, **so_far}
    return Prepared(*known, hit.passages, **made)


# The reply to a prepared question; the model is asked here.
async def finish(prepared: Prepared) -> Reply:
    if prepared.reply:
        return prepared.reply
    sources = [source_of(passage) for passage in prepared.passages]
    if prepared.level >= degrade.SEARCH_ONLY:
        written = search_only(prepared.lang, len(sources))
    else:
        spare = prepared.level >= degrade.SPARE_FIRST
        asked = (prepared.messages, sources, prepared.given, prepared.lang)
        written = await write_answer(*asked, spare_first=spare)
    made = {"model": written.model, "tokens": written.tokens, "cost_usd": written.cost_usd}
    if written.status == "not_found":
        log.info("content gap", extra={"reason": "model", "passages": len(prepared.passages)})
        return replace(not_found(prepared.understood, prepared.lang), **made)
    citations = [citation(n, prepared.passages[n - 1]) for n in written.cited]
    checked = {"verified": written.verified, "draft": written.draft}
    reply = Reply(written.status, written.text, citations, **made, **checked)
    if prepared.asked and reply.status == "answered" and reply.verified:
        await keep(prepared, reply)
    return reply


# Keep an answer for the next student of the same kind; never one from a weaker search.
async def keep(prepared: Prepared, reply: Reply) -> None:
    if not prepared.degraded:
        cited = [item.n for item in reply.citations]
        answer = (prepared.asked, prepared.passages, reply.text, cited)
        await cached.keep(get_engine(), *answer, narrow=prepared.level >= degrade.NARROW)


# The exchange as the message log keeps it.
def exchange_of(prepared: Prepared, reply: Reply, answer_id: str, answer_ms: int) -> Exchange:
    understood = prepared.understood
    # A withheld answer lists its sources without having cited them.
    cited = {item.n for item in reply.citations} if reply.status == "answered" else set()
    numbered = enumerate(prepared.passages, 1)
    stored = STORED_AS.get(prepared.signal or "")
    return Exchange(
        prepared.conversation_id,
        answer_id,
        stored or prepared.question,
        stored or understood.standalone,
        reply.text,
        prepared.signal or understood.intent,
        prepared.lang,
        reply.status,
        asdict(understood.cohort),
        [(n, str(passage.chunk_id), n in cited) for n, passage in numbered],
        reply.model,
        "answer.v1" if reply.model else None,
        reply.tokens,
        reply.cost_usd,
        {**prepared.stages, "prepare": prepared.prepare_ms, "answer": answer_ms},
        verified=reply.verified,
        draft=reply.draft,
        user_id=prepared.user_id,
        cache=prepared.cache,
        degrade_level=prepared.level,
    )


# Keep the exchange: in the log, and in the memory for follow-ups. Both at once, so that a slow log
# does not hold the memory back, and shielded, so that a student who leaves does not lose them.
async def remember(prepared: Prepared, reply: Reply, answer_id: str, answer_ms: int) -> None:
    writes = [record_exchange(exchange_of(prepared, reply, answer_id, answer_ms))]
    if prepared.understood.intent not in NOT_REMEMBERED:
        exchange = (prepared.conversation_id, prepared.question, reply.text)
        # A summary is written by a model, so none at the level that asks no model.
        writes.append(append(*exchange, may_summarise=prepared.level < degrade.SEARCH_ONLY))
    with span("save"):
        await asyncio.shield(asyncio.gather(*writes))
