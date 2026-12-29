"""Fixtures for the chat tests: scripted model replies, set passages and a memory that records."""

import pytest
from chat_fakes import PASSAGE, Index, Remembered, read_events
from fastapi.testclient import TestClient

from app.chat import access, cached, pipeline
from app.corpus.public import Context
from app.llm_gateway import gateway
from app.llm_gateway.providers import FakeProvider
from app.main import create_app


# A client that sees server errors as responses, like a real browser would.
@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(), raise_server_exceptions=False)


@pytest.fixture(autouse=True)
def remembered(monkeypatch) -> Remembered:
    memory = Remembered()
    # The message log has its own tests on a real database; here nothing is written.
    for name in ("load", "append", "keep_summary", "recent_turns", "record_exchange"):
        monkeypatch.setattr(pipeline, name, getattr(memory, name))
    monkeypatch.setattr(access, "owner_of", memory.owner_of)
    return memory


# Without a state of the index nothing is cached: only the cache tests give one.
@pytest.fixture(autouse=True)
def no_cache(monkeypatch) -> None:
    async def no_state(engine):
        return None

    monkeypatch.setattr(cached, "live_state", no_state)


# An index with a state, for the tests of the caches.
@pytest.fixture
def index(monkeypatch, found) -> Index:
    fake = Index()
    monkeypatch.setattr(cached, "live_state", fake.live_state)
    monkeypatch.setattr(cached, "get_contexts", fake.get_contexts)
    monkeypatch.setattr(cached, "rules_for", fake.rules_for)
    return fake


# What the search and rerank stages hand to the answer; empty means nothing was found.
@pytest.fixture
def found(monkeypatch):
    asked = []

    def _found(*passages: Context) -> list:
        async def find(question: str, cohort):
            asked.append((question, cohort))
            return list(passages), None, False

        monkeypatch.setattr(pipeline, "find_passages", find)
        return asked

    _found(PASSAGE)
    return _found


# Script the model's replies in order; returns the provider, which records what it was sent.
@pytest.fixture
def replies(monkeypatch):
    def _replies(*texts: str) -> FakeProvider:
        provider = FakeProvider(list(texts))
        monkeypatch.setitem(gateway.PROVIDERS, "fake", lambda: provider)
        return provider

    return _replies


# Ask over HTTP: the text shown, the final event and every event.
@pytest.fixture
def ask(client):
    def _ask(message: str, **body) -> tuple[str, dict, list]:
        events, _ = read_events(client, {"message": message, **body})
        said = "".join(data["text"] for name, data in events if name == "token")
        return said, dict(events)["final"], events

    return _ask
