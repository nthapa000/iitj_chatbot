"""POST /v1/chat: the answer as server-sent events (DESIGN sections 8.1 and 8.2)."""

import logging
import re
import time
from collections.abc import AsyncIterator
from typing import Literal

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator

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
from app.chat.pipeline import Prepared, citation, elapsed_ms, finish, prepare, remember
from app.corpus.public import Mode, Program
from app.retrieval.public import Cohort
from app.shared.public import AppError, ErrorCode, get_request_id

MAX_MESSAGE_CHARS = 1000  # our choice for v1: a question, not an essay
router = APIRouter(prefix="/v1")
log = logging.getLogger("askiitj.chat")


# What the student tells us about themselves, until sign-in does (PR 6.1).
class CohortIn(BaseModel):
    program: Program | None = None
    mode: Mode | None = None
    joined: int | None = Field(default=None, ge=200801, le=209912)  # YYYYMM

    @field_validator("joined")
    @classmethod
    def ends_in_a_month(cls, joined: int | None) -> int | None:
        if joined is not None and not 1 <= joined % 100 <= 12:
            raise ValueError("joined is the joining month as YYYYMM")
        return joined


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


# meta, sources, the answer word by word, final; the answer is complete before any of it goes out.
async def event_stream(request_id: str, prepared: Prepared) -> AsyncIterator[str]:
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
        reply = await finish(prepared)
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


@router.post("/chat")
async def chat(body: ChatRequest) -> StreamingResponse:
    cohort = Cohort(**body.cohort.model_dump()) if body.cohort else Cohort()
    prepared = await prepare(body.message, body.conversation_id, body.lang, cohort)
    headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    events = event_stream(get_request_id(), prepared)
    return StreamingResponse(events, media_type="text/event-stream", headers=headers)
