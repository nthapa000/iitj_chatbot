"""POST /v1/chat: the answer as server-sent events (DESIGN sections 8.1 and 8.2)."""

import asyncio
import json
import logging
import re
import time
from collections.abc import AsyncIterator
from dataclasses import replace
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.chat.access import cohort_of, usable_conversation
from app.chat.api import router as api_router
from app.chat.events import (
    CohortUsed,
    ErrorBody,
    ErrorEvent,
    FinalEvent,
    MetaEvent,
    Source,
    SourcesEvent,
    TokenEvent,
    sse,
)
from app.chat.lookup import numbers_to_look_up, prepare_lookup
from app.chat.pipeline import Prepared, Reply, citation, elapsed_ms, finish, prepare, remember
from app.corpus.public import Mode, Program
from app.identity.public import (
    Joined,
    User,
    add_tokens,
    caller,
    check_lookups,
    check_rate,
    check_tokens,
    current_user,
)
from app.shared.public import (
    AppError,
    ErrorCode,
    flush_telemetry,
    get_request_id,
    start_span,
    within,
)

MAX_MESSAGE_CHARS = 1000  # our choice for v1: a question, not an essay
router = APIRouter(prefix="/v1")
router.include_router(api_router)  # history, feedback, sources and suggestions
log = logging.getLogger("askiitj.chat")


# What the request says about the student: a tapped clarify option, or a guest's own words.
class CohortIn(BaseModel):
    program: Program | None = None
    mode: Mode | None = None
    joined: Joined | None = None  # YYYYMM


# Body of POST /v1/chat (DESIGN section 8.1).
class ChatRequest(BaseModel):
    conversation_id: str | None = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)
    lang: Literal["en", "hi", "hi-Latn"] | None = None
    cohort: CohortIn | None = None


# The sources card: what the passages are, before the answer is written.
def sources_of(prepared: Prepared) -> SourcesEvent:
    cited = [citation(n, passage) for n, passage in enumerate(prepared.passages, 1)]
    return SourcesEvent(items=[Source(**item.model_dump()) for item in cited])


# The error envelope as an event: all that is left once the stream has started.
def error_event(error: AppError, request_id: str) -> str:
    body = ErrorBody(code=error.code, message=error.message, request_id=request_id)
    return sse("error", ErrorEvent(error=body))


# The answer, with its tokens counted against the student's day; `who` is None for a guest.
async def answer_and_count(prepared: Prepared, who: str | None) -> Reply:
    reply = await finish(prepared)
    if who:
        await add_tokens(who, reply.tokens.get("in", 0) + reply.tokens.get("out", 0))
    return reply


# The events of one answer under the span of its question, which ends with them.
async def traced(events: AsyncIterator[str], root, prepared: Prepared) -> AsyncIterator[str]:
    attributes = {"intent": prepared.understood.intent, "level": prepared.level}
    root.set_attributes(attributes | {"cache": prepared.cache or "none"})
    try:
        while True:
            with within(root):  # entered anew each time: it may not stay open across a yield
                event = await anext(events, None)
            if event is None:
                return
            if event.startswith("event: final"):
                root.set_attribute("status", json.loads(event.split("data: ", 1)[1])["status"])
            yield event
    finally:
        root.end()
        await flush_telemetry()


# meta, sources, the answer word by word, final; the answer is complete before any of it goes out.
async def event_stream(
    request_id: str, prepared: Prepared, who: str | None = None
) -> AsyncIterator[str]:
    cohort = prepared.understood.cohort
    used = CohortUsed(program=cohort.program, mode=cohort.mode, joined=cohort.joined)
    meta = MetaEvent(
        request_id=request_id, conversation_id=prepared.conversation_id, cohort_used=used
    )
    yield sse("meta", meta)
    if prepared.passages:
        yield sse("sources", sources_of(prepared))
    started = time.monotonic()
    try:
        # Shielded, so that leaving early does not leave the tokens uncounted.
        reply = await asyncio.shield(answer_and_count(prepared, who))
    except AppError as error:
        yield error_event(error, request_id)
        return
    except Exception as error:
        log.error("answer failed", extra={"error_type": type(error).__name__})
        yield error_event(AppError(ErrorCode.INTERNAL, "Something went wrong."), request_id)
        return
    for piece in re.findall(r"\S+\s*", reply.text):
        yield sse("token", TokenEvent(text=piece))
    final = FinalEvent(
        status=reply.status,
        verified=reply.verified,
        citations=reply.citations,
        cohort_used=used,
        clarify=reply.clarify,
        office=reply.office,
        erp_link=reply.erp_link,
    )
    yield sse("final", final)
    await remember(prepared, reply, final.answer_id, elapsed_ms(started))


# Guests are answered too, less often. Limits are checked before anything costs money.
@router.post("/chat")
async def chat(
    body: ChatRequest, request: Request, user: Annotated[User | None, Depends(current_user)]
) -> StreamingResponse:
    who = caller(user, request)
    await check_rate(who, signed_in=user is not None)
    numbers = numbers_to_look_up(body.message)
    if numbers:  # no model is asked, so no tokens; the lookups have their own limits
        await check_lookups(user, request)
    elif user:
        await check_tokens(who)
    given = await usable_conversation(body.conversation_id, user)
    told = body.cohort.model_dump(exclude_none=True) if body.cohort else {}
    cohort = cohort_of(user, told)
    root = start_span("question")  # ended with the last event of the answer
    try:
        with within(root):
            if numbers:
                prepared = await prepare_lookup(numbers, body.message, given, body.lang, cohort)
            else:
                prepared = await prepare(body.message, given, body.lang, cohort)
    except BaseException:
        root.end()
        raise
    prepared = replace(prepared, user_id=user.user_id if user else None)
    headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    stream = event_stream(get_request_id(), prepared, who if user else None)
    events = traced(stream, root, prepared)
    return StreamingResponse(events, media_type="text/event-stream", headers=headers)
