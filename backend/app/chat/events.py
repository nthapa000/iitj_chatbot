"""The server-sent events of POST /v1/chat, as Pydantic models (DESIGN section 8.2)."""

import uuid
from typing import Literal

from pydantic import BaseModel, Field


# The student's cohort as the server used it; fields stay null until identity exists (PR 6.1).
class CohortUsed(BaseModel):
    program: str | None = None
    mode: str | None = None
    joined: int | None = None


# First event: ids the UI needs before any text arrives.
class MetaEvent(BaseModel):
    request_id: str
    conversation_id: str
    cohort_used: CohortUsed


# One piece of the answer text.
class TokenEvent(BaseModel):
    text: str


# One cited source, built by code from a chunk id (never by the model).
class Citation(BaseModel):
    n: int
    chunk_id: str
    title: str
    page: int
    section: str | None = None
    published: str | None = None  # not every document is dated
    official_url: str


class Source(BaseModel):
    n: int
    chunk_id: str
    title: str
    page: int
    published: str | None = None


# Early event: what the answer is being written from, so the card shows while the student waits.
class SourcesEvent(BaseModel):
    items: list[Source]


# Last event: the answer's status, citations and extras (clarify, office, erp link).
class FinalEvent(BaseModel):
    answer_id: str = Field(default_factory=lambda: f"ans_{uuid.uuid4().hex[:12]}")
    status: Literal["answered", "not_found", "clarify", "personal", "could_not_verify", "blocked"]
    verified: bool = False
    citations: list[Citation] = []
    cohort_used: CohortUsed
    clarify: dict | None = None
    office: dict | None = None
    erp_link: str | None = None


class ErrorBody(BaseModel):
    code: str
    message: str
    request_id: str


# Sent instead of `final` when the stream breaks after it has started.
class ErrorEvent(BaseModel):
    error: ErrorBody


# Format one event the way browsers expect: "event: name", "data: json", blank line.
def sse(name: str, event: BaseModel) -> str:
    return f"event: {name}\ndata: {event.model_dump_json()}\n\n"
