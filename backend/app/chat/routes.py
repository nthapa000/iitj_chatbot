"""POST /v1/chat: streams a stub answer as server-sent events (real answers arrive in PR 5.2)."""

import uuid
from collections.abc import AsyncIterator
from functools import lru_cache
from typing import Literal

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.chat.events import (
    CohortUsed,
    ErrorBody,
    ErrorEvent,
    FinalEvent,
    MetaEvent,
    TokenEvent,
    sse,
)
from app.llm_gateway.public import ChatMessage, Prompt, load_prompt, stream
from app.shared.public import AppError, get_request_id

MAX_MESSAGE_CHARS = 1000  # our choice for v1: a question, not an essay
router = APIRouter(prefix="/v1")


# Body of POST /v1/chat (DESIGN section 8.1).
class ChatRequest(BaseModel):
    conversation_id: str | None = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)
    lang: Literal["en", "hi", "hi-Latn"] | None = None


# The stub's system prompt is read once from its versioned file.
@lru_cache
def stub_prompt() -> Prompt:
    return load_prompt("chat", "stub", 1)


# System rules first, then the student's text as a separate user message (never mixed in).
def build_messages(message: str) -> list[ChatMessage]:
    system = ChatMessage(role="system", content=stub_prompt().render())
    return [system, ChatMessage(role="user", content=message)]


# Yield the SSE text: meta, the first token, the rest, then final (or an error event).
async def event_stream(
    request_id: str, conversation_id: str, first: str | None, rest: AsyncIterator[str]
) -> AsyncIterator[str]:
    cohort = CohortUsed()
    yield sse(
        "meta",
        MetaEvent(request_id=request_id, conversation_id=conversation_id, cohort_used=cohort),
    )
    if first is not None:
        yield sse("token", TokenEvent(text=first))
    try:
        async for text in rest:
            yield sse("token", TokenEvent(text=text))
    except AppError as error:
        body = ErrorBody(code=error.code, message=error.message, request_id=request_id)
        yield sse("error", ErrorEvent(error=body))
        return
    yield sse("final", FinalEvent(status="answered", verified=False, cohort_used=cohort))


# Start the model stream and read its first token before replying, so a dead provider is a
# normal 503 error response; only a failure after that becomes an `error` event.
@router.post("/chat")
async def chat(body: ChatRequest) -> StreamingResponse:
    tokens = stream(build_messages(body.message), prompt_name="stub", prompt_version="v1")
    first = await anext(tokens, None)
    conversation_id = body.conversation_id or f"c_{uuid.uuid4().hex[:12]}"
    events = event_stream(get_request_id(), conversation_id, first, tokens)
    headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    return StreamingResponse(events, media_type="text/event-stream", headers=headers)
