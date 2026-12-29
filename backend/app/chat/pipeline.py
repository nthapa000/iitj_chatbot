"""One question, from the message to what the student is told (DESIGN flow F2, p19).

`prepare` does everything before the answer is written, so that a failure there is a normal error
response; `finish` writes the answer while the stream is open.
"""

import asyncio
import logging
import re
import secrets
from dataclasses import dataclass, field

from sqlalchemy.exc import ProgrammingError, SQLAlchemyError

from app.chat.events import Citation
from app.config import Settings
from app.corpus.public import Context, RuleSet, RulesNotLoadedError, get_contexts
from app.generation.public import build_messages, office_for, say, student_line, write_answer
from app.llm_gateway.public import ChatMessage
from app.memory.public import append, keep_summary, load
from app.retrieval.public import Cohort, rerank, search
from app.shared.public import AppError, ErrorCode, get_engine, today
from app.understanding.public import Understood, understand

ERP_LINK = "https://erp.iitj.ac.in"
CONTEXT_MAX_TOKENS = 1200  # DESIGN section 13, small to big
# Embedding, search and rerank together; each model call has its own shorter limit.
SEARCH_TIMEOUT_SECONDS = 12
# The shape of the ids issued here: long enough that nobody can guess another student's.
SERVER_ID = re.compile(r"c_[A-Za-z0-9_-]{32}")
LANGUAGES = {"en": "English", "hi": "Hindi", "hi-Latn": "Hinglish"}
# Exchanges a follow-up cannot lean on.
NOT_REMEMBERED = ("chit_chat", "personal", "off_topic")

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


# Search, rerank and read around the best passages. No passages means not found.
async def find_passages(question: str, cohort: Cohort) -> tuple[list[Context], RuleSet | None]:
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
        return [], None
    except (SQLAlchemyError, OSError) as error:
        log.error("database unreachable", extra={"error_type": type(error).__name__})
        message = "The documents cannot be searched just now. Please try again in a moment."
        raise AppError(ErrorCode.UPSTREAM_UNAVAILABLE, message) from error
    return contexts, found.rules


# The id the client gave when it is one of ours, else a new one.
def conversation_of(given: str | None) -> str:
    if given and SERVER_ID.fullmatch(given):
        return given
    return f"c_{secrets.token_urlsafe(24)}"


# Understand the message and, when it needs an answer, find the passages and build the prompt.
async def prepare(
    message: str, conversation_id: str | None, lang: str | None, cohort: Cohort
) -> Prepared:
    conversation = conversation_of(conversation_id)
    memory = await load(conversation)
    understood = await understand(message, memory.turns, memory.summary, cohort)
    # What the student wrote decides; the language of the screen settles an English question.
    lang = understood.lang if understood.lang != "en" else lang or "en"
    summary = "" if understood.new_topic else memory.summary
    if understood.new_topic:
        await keep_summary(conversation, "")
    known = (conversation, message, understood, lang)
    if reply := without_search(understood, lang):
        return Prepared(*known, reply=reply)
    passages, rules = await find_passages(understood.standalone, understood.cohort)
    if not passages:
        return Prepared(*known, reply=not_found(understood, lang))
    student = f"{student_line(understood.cohort, rules, today())}\nReply in: {LANGUAGES[lang]}"
    messages = build_messages(understood.standalone, student, summary, passages)
    return Prepared(*known, passages, messages)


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


# The reply to a prepared question; the model is asked here.
async def finish(prepared: Prepared) -> Reply:
    if prepared.reply:
        return prepared.reply
    written = await write_answer(prepared.messages, len(prepared.passages), prepared.lang)
    if written.status == "not_found":
        log.info("content gap", extra={"reason": "model", "passages": len(prepared.passages)})
        return not_found(prepared.understood, prepared.lang)
    citations = [citation(n, prepared.passages[n - 1]) for n in written.cited]
    return Reply(written.status, written.text, citations)


# Keep the exchange for follow-ups.
async def remember(prepared: Prepared, reply: Reply) -> None:
    if prepared.understood.intent not in NOT_REMEMBERED:
        await append(prepared.conversation_id, prepared.question, reply.text)
