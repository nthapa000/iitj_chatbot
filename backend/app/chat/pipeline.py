"""One question, from the message to what the student is told (DESIGN flow F2, p19).

`prepare` does everything before the answer is written, so that a failure there is a normal error
response; `finish` writes the answer while the stream is open.
"""

import asyncio
import logging
import re
import secrets
import time
from dataclasses import asdict, dataclass, field, replace

from sqlalchemy.exc import ProgrammingError, SQLAlchemyError

from app.chat import log as message_log
from app.chat.events import Citation
from app.chat.log import Exchange
from app.config import Settings
from app.corpus.public import Context, RuleSet, RulesNotLoadedError, get_contexts
from app.generation.public import (
    Source,
    build_messages,
    contact_of,
    known_facts,
    office_for,
    say,
    student_line,
    write_answer,
)
from app.guardrails.public import Guarded, guard_input
from app.llm_gateway.public import ChatMessage
from app.memory.public import Memory, Turn, append, keep_summary, load
from app.retrieval.public import Cohort, rerank, search
from app.shared.public import AppError, ErrorCode, get_engine, today
from app.understanding.public import Understood, lang_of, understand

ERP_LINK = "https://erp.iitj.ac.in"
CONTEXT_MAX_TOKENS = 1200  # DESIGN section 13, small to big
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


@dataclass(frozen=True)
class Reply:
    """What the student is told, and what comes with it."""

    status: str
    text: str
    citations: list[Citation] = field(default_factory=list)
    clarify: dict | None = None
    office: dict | None = None
    erp_link: str | None = None
    # What wrote the answer, for the message log.
    model: str | None = None
    tokens: dict = field(default_factory=dict)
    cost_usd: float = 0.0
    verified: bool = False  # every citation, number and date was checked (G1)
    draft: str | None = None


@dataclass(frozen=True)
class Prepared:
    """Everything known about one question before its answer is written."""

    conversation_id: str
    question: str
    understood: Understood
    lang: str
    passages: list[Context] = field(default_factory=list)
    messages: list[ChatMessage] = field(default_factory=list)
    reply: Reply | None = None  # set when no answer has to be written
    prepare_ms: int = 0
    given: str = ""  # what code knows about the student, which an answer may repeat
    signal: str | None = None  # why the input guard stopped the message
    degraded: bool = False  # the search ran without meaning search or without the rerank
    user_id: str | None = None  # None for a guest


# Messages that are never searched for.
def without_search(understood: Understood, lang: str) -> Reply | None:
    if understood.intent == "chit_chat":
        return Reply("answered", say("chit_chat", lang))
    if understood.intent == "personal":
        return Reply("personal", say("personal", lang), erp_link=ERP_LINK)
    if understood.intent == "off_topic":
        return Reply("blocked", say("off_topic", lang))
    if understood.clarify:
        return Reply("clarify", understood.clarify["question"], clarify=understood.clarify)
    return None


# The documents do not answer: say so and name the office that can.
def not_found(understood: Understood, lang: str) -> Reply:
    office = office_for(understood.standalone, understood.cohort)
    name, email = office["name"], office["email"]
    contact = f"{name} ({email})" if email else name
    return Reply("not_found", say("not_found", lang, contact=contact), office=office)


# Search, rerank and read around the best passages. No passages means not found. The last value
# says that a part of the search could not run.
async def find_passages(
    question: str, cohort: Cohort
) -> tuple[list[Context], RuleSet | None, bool]:
    engine, settings = get_engine(), Settings()
    try:
        # A stalled database must not hold the student: a TimeoutError is an OSError, below.
        async with asyncio.timeout(SEARCH_TIMEOUT_SECONDS):
            found = await search(engine, question, cohort, settings.embed_model)
            chosen = await rerank(engine, question, found.hits, settings)
            ids = [item.hit.chunk_id for item in chosen.passages]
            contexts = await get_contexts(engine, ids, CONTEXT_MAX_TOKENS) if ids else []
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
    guarded = guard_input(message)
    if guarded.signal:
        return stopped(conversation, guarded, lang, cohort)
    message = guarded.text
    kept = memory is None  # a dialogue passed in is never written back
    if kept:
        memory = await memory_of(conversation, conversation_id)
    understood = await understand(message, memory.turns, memory.summary, cohort)
    lang = reply_language(understood.lang, lang)
    summary = "" if understood.new_topic else memory.summary
    if understood.new_topic and kept:
        await keep_summary(conversation, "")
    known = (conversation, message, understood, lang)
    if reply := without_search(understood, lang):
        return Prepared(*known, reply=reply, prepare_ms=elapsed_ms(started))
    passages, rules, degraded = await find_passages(understood.standalone, understood.cohort)
    if not passages:
        reply = not_found(understood, lang)
        return Prepared(*known, reply=reply, prepare_ms=elapsed_ms(started), degraded=degraded)
    student = f"{student_line(understood.cohort, rules, today())}\nReply in: {LANGUAGES[lang]}"
    messages = build_messages(understood.standalone, student, summary, passages)
    given = "\n".join(known_facts(understood.cohort, rules))
    searched = {"given": given, "degraded": degraded}
    return Prepared(*known, passages, messages, prepare_ms=elapsed_ms(started), **searched)


# A citation is made by code from the passage, never by the model (AGENTS 3.3).
def citation(number: int, passage: Context) -> Citation:
    return Citation(
        n=number,
        chunk_id=str(passage.chunk_id),
        title=passage.title,
        page=passage.page,
        section=passage.section,
        published=passage.published.isoformat() if passage.published else None,
        official_url=passage.url,
    )


# Everything a passage states, as the model was shown it: its heading, its text and its date.
def source_of(passage: Context) -> Source:
    words = "\n".join(filter(None, (passage.title, passage.section, passage.text)))
    return Source(words, passage.published.isoformat() if passage.published else "")


# The reply to a prepared question; the model is asked here.
async def finish(prepared: Prepared) -> Reply:
    if prepared.reply:
        return prepared.reply
    sources = [source_of(passage) for passage in prepared.passages]
    written = await write_answer(prepared.messages, sources, prepared.given, prepared.lang)
    made = {"model": written.model, "tokens": written.tokens, "cost_usd": written.cost_usd}
    if written.status == "not_found":
        log.info("content gap", extra={"reason": "model", "passages": len(prepared.passages)})
        return replace(not_found(prepared.understood, prepared.lang), **made)
    citations = [citation(n, prepared.passages[n - 1]) for n in written.cited]
    checked = {"verified": written.verified, "draft": written.draft}
    return Reply(written.status, written.text, citations, **made, **checked)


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
        {"prepare": prepared.prepare_ms, "answer": answer_ms},
        verified=reply.verified,
        draft=reply.draft,
        user_id=prepared.user_id,
    )


# Keep the exchange: in the log, and in the memory for follow-ups. Both at once, so that a slow log
# does not hold the memory back, and shielded, so that a student who leaves does not lose them.
async def remember(prepared: Prepared, reply: Reply, answer_id: str, answer_ms: int) -> None:
    writes = [record_exchange(exchange_of(prepared, reply, answer_id, answer_ms))]
    if prepared.understood.intent not in NOT_REMEMBERED:
        writes.append(append(prepared.conversation_id, prepared.question, reply.text))
    await asyncio.shield(asyncio.gather(*writes))
