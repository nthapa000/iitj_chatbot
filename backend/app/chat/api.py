"""History, feedback, sources and suggestions: the chat's plain endpoints (DESIGN section 8.1)."""

import asyncio
import base64
import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError

from app.chat import history, pipeline
from app.chat.suggestions import suggest
from app.corpus.public import get_cited_chunk
from app.identity.public import User, clear_session, delete_account, signed_in
from app.memory.public import forget
from app.shared.public import AppError, ErrorCode

PAGE, LARGEST_PAGE = 20, 50
MAX_COMMENT_CHARS = 500
DB_TIMEOUT_SECONDS = 3.0

router = APIRouter()
log = logging.getLogger("askiitj.chat")
SignedIn = Annotated[User, Depends(signed_in)]


class ConversationItem(BaseModel):
    conversation_id: str
    title: str | None
    created_at: datetime


class ConversationList(BaseModel):
    items: list[ConversationItem]
    next_cursor: str | None


class CitationRef(BaseModel):
    n: int
    chunk_id: str
    cited: bool


class Message(BaseModel):
    message_id: str
    role: str
    text: str
    status: str | None
    verified: bool | None
    created_at: datetime
    citations: list[CitationRef]


class Conversation(BaseModel):
    conversation_id: str
    messages: list[Message]


class FeedbackIn(BaseModel):
    answer_id: str = Field(max_length=64)
    rating: Literal[1, -1]
    reason: Literal["wrong", "outdated", "incomplete", "other"] | None = None
    comment: str | None = Field(default=None, max_length=MAX_COMMENT_CHARS)


class SourceView(BaseModel):
    chunk_id: str
    title: str
    section: str | None
    page: int
    bbox: list[float] | None
    published: date | None
    official_url: str
    text: str
    file_url: str | None = None  # the stored copies are private to the pipeline (D-093)


class Suggestions(BaseModel):
    questions: list[str]


def not_found() -> AppError:
    return AppError(ErrorCode.NOT_FOUND, "We could not find that.")


# A database that is down or slow is a 503, never a hang.
@asynccontextmanager
async def reachable() -> AsyncIterator[None]:
    try:
        async with asyncio.timeout(DB_TIMEOUT_SECONDS):
            yield
    except (SQLAlchemyError, OSError) as error:
        log.error("database unreachable", extra={"error_type": type(error).__name__})
        message = "This cannot be reached just now. Please try again in a moment."
        raise AppError(ErrorCode.UPSTREAM_UNAVAILABLE, message) from error


# The cursor is where the last page ended; opaque to the client.
def cursor_of(row: dict) -> str:
    end = [row["created_at"].isoformat(), row["conversation_id"]]
    return base64.urlsafe_b64encode(json.dumps(end).encode()).decode()


def read_cursor(cursor: str) -> tuple[datetime, str]:
    try:
        created_at, conversation_id = json.loads(base64.urlsafe_b64decode(cursor))
        return datetime.fromisoformat(created_at), str(conversation_id)
    except (ValueError, TypeError) as error:
        raise AppError(ErrorCode.VALIDATION_ERROR, "That page does not exist.") from error


@router.get("/conversations")
async def list_conversations(
    user: SignedIn,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=LARGEST_PAGE)] = PAGE,
) -> ConversationList:
    before = read_cursor(cursor) if cursor else None
    async with reachable():
        # One more than asked, to know whether another page follows.
        found = await history.conversations(pipeline.get_engine(), user.user_id, limit + 1, before)
    items = found[:limit]
    next_cursor = cursor_of(items[-1]) if len(found) > limit else None
    return ConversationList(
        items=[ConversationItem(**row) for row in items], next_cursor=next_cursor
    )


@router.get("/conversations/{conversation_id}")
async def read_conversation(conversation_id: str, user: SignedIn) -> Conversation:
    async with reachable():
        found = await history.messages(pipeline.get_engine(), user.user_id, conversation_id)
    if found is None:
        raise not_found()
    said = [Message(**row, text=row["text_masked"]) for row in found]
    return Conversation(conversation_id=conversation_id, messages=said)


# The log first, then the short memory: neither may keep what the student deleted.
@router.delete("/conversations/{conversation_id}", status_code=204)
async def delete_conversation(conversation_id: str, user: SignedIn) -> None:
    async with reachable():
        gone = await history.delete(pipeline.get_engine(), user.user_id, conversation_id)
    if not gone:
        raise not_found()
    await forget(conversation_id)


# Everything kept about the student: their words first, then the account and the session (FR9).
@router.delete("/me", status_code=204)
async def delete_me(user: SignedIn, response: Response) -> None:
    async with reachable():
        conversations = await history.delete_all(pipeline.get_engine(), user.user_id)
    for conversation_id in conversations:
        await forget(conversation_id)
    await delete_account(pipeline.get_engine(), user.user_id)
    clear_session(response)


@router.post("/feedback", status_code=204)
async def give_feedback(body: FeedbackIn, user: SignedIn) -> None:
    async with reachable():
        given = history.Feedback(**body.model_dump())
        kept = await history.keep_feedback(pipeline.get_engine(), user.user_id, given)
    if not kept:
        raise not_found()


# Open to guests: it shows an official document's own words.
@router.get("/sources/{chunk_id}")
async def source(chunk_id: UUID) -> SourceView:
    async with reachable():
        found = await get_cited_chunk(pipeline.get_engine(), chunk_id)
    if found is None:
        raise not_found()
    return SourceView(chunk_id=str(chunk_id), **found)


@router.get("/suggestions")
async def suggestions(lang: Literal["en", "hi", "hi-Latn"] = "en") -> Suggestions:
    return Suggestions(questions=suggest(lang))
