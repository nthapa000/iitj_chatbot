"""Providers: the `fake` and `down` stand-ins used by tests and local development."""

import random
import re
from collections.abc import AsyncIterator
from typing import Protocol

from app.llm_gateway.models import ChatMessage, Usage
from app.shared.public import AppError, ErrorCode

STUB_REPLY = (
    "This is a test answer from the fake provider. "
    "Retrieval is not connected yet, so nothing here is verified."
)


# What every provider offers; the gateway only talks to this shape.
class Provider(Protocol):
    name: str

    async def complete(
        self, messages: list[ChatMessage], model: str, max_tokens: int
    ) -> tuple[str, Usage]: ...

    def stream(
        self, messages: list[ChatMessage], model: str, max_tokens: int
    ) -> AsyncIterator[str | Usage]: ...

    async def embed(
        self, texts: list[str], model: str, dim: int
    ) -> tuple[list[list[float]], int]: ...

    async def rerank(self, query: str, passages: list[str]) -> list[float]: ...


# Count words as a stand-in for tokens (good enough for a fake).
def count_words(text: str) -> int:
    return len(text.split())


# Deterministic provider: same input, same output, no network. Tests can script the replies.
class FakeProvider:
    name = "fake"

    def __init__(self, replies: list[str] | None = None) -> None:
        self.replies = list(replies or [STUB_REPLY])
        self.calls: list[list[ChatMessage]] = []

    # Remember what the gateway sent, then pick the next scripted reply (the last one repeats).
    def _next_reply(self, messages: list[ChatMessage]) -> str:
        self.calls.append(messages)
        return self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]

    # Usage is derived from word counts so it is deterministic too.
    def _usage(self, messages: list[ChatMessage], reply: str) -> Usage:
        tokens_in = sum(count_words(message.content) for message in messages)
        return Usage(tokens_in=tokens_in, tokens_out=count_words(reply))

    async def complete(
        self, messages: list[ChatMessage], model: str, max_tokens: int
    ) -> tuple[str, Usage]:
        reply = self._next_reply(messages)
        return reply, self._usage(messages, reply)

    # Yield the reply word by word, then the usage as the last item.
    async def stream(
        self, messages: list[ChatMessage], model: str, max_tokens: int
    ) -> AsyncIterator[str | Usage]:
        reply = self._next_reply(messages)
        for token in re.findall(r"\S+\s*", reply):
            yield token
        yield self._usage(messages, reply)

    # A fixed-size unit vector seeded by the text, so equal texts give equal vectors.
    async def embed(self, texts: list[str], model: str, dim: int) -> tuple[list[list[float]], int]:
        vectors = []
        for text in texts:
            rng = random.Random(text)
            values = [rng.uniform(-1, 1) for _ in range(dim)]
            length = sum(value * value for value in values) ** 0.5
            vectors.append([value / length for value in values])
        return vectors, sum(count_words(text) for text in texts)

    # Score = share of the query words that appear in the passage (0 to 1).
    async def rerank(self, query: str, passages: list[str]) -> list[float]:
        query_words = set(query.lower().split())
        if not query_words:
            return [0.0 for _ in passages]
        return [len(query_words & set(p.lower().split())) / len(query_words) for p in passages]


# The standard failure the whole API uses when a model provider cannot answer.
def unavailable() -> AppError:
    message = "The assistant is temporarily unavailable. Please try again in a moment."
    return AppError(ErrorCode.UPSTREAM_UNAVAILABLE, message)


# A provider that is always down: how every fallback path is tested.
class DownProvider:
    name = "down"

    def _unavailable(self) -> AppError:
        return unavailable()

    async def complete(
        self, messages: list[ChatMessage], model: str, max_tokens: int
    ) -> tuple[str, Usage]:
        raise self._unavailable()

    async def stream(
        self, messages: list[ChatMessage], model: str, max_tokens: int
    ) -> AsyncIterator[str | Usage]:
        raise self._unavailable()
        yield  # pragma: no cover  (makes this an async generator)

    async def embed(self, texts: list[str], model: str, dim: int) -> tuple[list[list[float]], int]:
        raise self._unavailable()

    async def rerank(self, query: str, passages: list[str]) -> list[float]:
        raise self._unavailable()
