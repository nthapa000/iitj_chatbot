"""A question asked over HTTP and answered from a real database (PR 5.2.2), with fake models."""

import asyncio
import json
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.chat import cached, pipeline
from app.corpus.public import (
    Chunk,
    FetchedFile,
    SourceEntry,
    record_fetch,
    replace_chunks,
    retire_document,
    upsert_sources,
)
from app.llm_gateway import gateway
from app.llm_gateway.providers import FakeProvider
from app.main import create_app
from app.retrieval.public import (
    Point,
    VersionFacts,
    delete_versions,
    live_state,
    writable_builds,
    write_points,
)

PASSAGE = "Hostel laundry is done by a vendor on campus twice a week."
SOURCE = SourceEntry(
    source_id="students",
    base_url="https://iitj.ac.in/office-of-students/en/",
    office="students",
    crawl_plan="pages",
    seeds=["hostel"],
    authority_default=1,
)


@pytest.fixture
async def engine(migrated_database_url: str, monkeypatch):
    engine = create_async_engine(migrated_database_url)
    async with engine.begin() as connection:
        tables = "sources, index_versions, audit_log, conversations, messages, citations, feedback"
        await connection.execute(text(f"truncate {tables} cascade"))
    monkeypatch.setattr(pipeline, "get_engine", lambda: engine)
    yield engine
    await engine.dispose()


# One indexed passage, stored as the ingestion stages would store it.
async def index_one_passage(engine) -> str:
    await upsert_sources(engine, [SOURCE])
    url = "https://iitj.ac.in/office-of-students/en/hostel"
    file = FetchedFile(url, url, "office_page", "a" * 64, "raw/a", *[None] * 3)
    version = await record_fetch(engine, SOURCE, file)
    chunk_id = uuid4()
    chunk = Chunk(chunk_id, "page", PASSAGE, "Hostel.", 20, ["Laundry"], 1)
    await replace_chunks(engine, version.version_id, [chunk])
    (index,) = await writable_builds(engine, "fake-embed")
    point = Point(chunk_id, "page", None, 1, PASSAGE, [1.0] + [0.0] * 1023)
    facts = VersionFacts(version.version_id, "doc", "office_page", 1, "current", "en", "Hostel")
    await write_points(engine, index, facts, [point])
    return version.version_id


async def events_of(question: str, **body) -> dict[str, dict]:
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post("/v1/chat", json={"message": question, **body})
    blocks = [block.split("\n", 1) for block in response.text.split("\n\n") if block]
    return {name[7:]: json.loads(data[6:]) for name, data in blocks}


async def test_an_indexed_passage_answers_with_its_citation(engine, monkeypatch) -> None:
    await index_one_passage(engine)
    provider = FakeProvider(["A vendor does the hostel laundry twice a week [1]."])
    monkeypatch.setitem(gateway.PROVIDERS, "fake", lambda: provider)

    events = await events_of("hostel laundry vendor")

    assert events["final"]["status"] == "answered", events
    (cited,) = events["final"]["citations"]
    assert cited["official_url"].endswith("/hostel") and cited["section"] == "Laundry"
    assert PASSAGE in provider.calls[-1][1].content


async def test_an_empty_index_names_an_office(engine) -> None:
    events = await events_of("hostel laundry vendor")

    assert events["final"]["status"] == "not_found"
    assert events["final"]["office"]["name"] == "Office of Students"


# A database that was never loaded (no rules, or no tables) is not an error to the student.
async def test_a_database_without_rules_is_not_found(engine) -> None:
    body = {"program": "MTech", "joined": 202507}
    transport = ASGITransport(app=create_app())
    async with engine.begin() as connection:
        await connection.execute(text("truncate rules"))
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post("/v1/chat", json={"message": "fees", "cohort": body})

    assert response.status_code == 200 and '"status":"not_found"' in response.text


async def test_an_unreachable_database_gives_the_error_envelope(monkeypatch) -> None:
    url = "postgresql+psycopg://nobody:nothing@127.0.0.1:1/none?connect_timeout=2"
    engine = create_async_engine(url)
    monkeypatch.setattr(pipeline, "get_engine", lambda: engine)

    transport = ASGITransport(app=create_app(), raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post("/v1/chat", json={"message": "hostel laundry"})

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "UPSTREAM_UNAVAILABLE"
    await engine.dispose()


async def test_a_search_that_hangs_gives_the_error_envelope(engine, monkeypatch) -> None:
    async def hangs(*args, **kwargs):
        await asyncio.sleep(5)

    monkeypatch.setattr(pipeline, "search", hangs)
    monkeypatch.setattr(pipeline, "SEARCH_TIMEOUT_SECONDS", 0.1)

    transport = ASGITransport(app=create_app(), raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post("/v1/chat", json={"message": "hostel laundry"})

    assert response.status_code == 503


# A cached answer: asked once, served again, and gone once its document is retired.
async def test_a_cached_answer_is_gone_once_its_document_is_retired(engine, monkeypatch) -> None:
    version_id = await index_one_passage(engine)
    async with engine.connect() as connection:
        query = text("select doc_id from document_versions where version_id = :id")
        doc_id = (await connection.execute(query, {"id": version_id})).scalar_one()
    monkeypatch.setattr(cached, "live_state", live_state)  # conftest keeps other tests uncached
    provider = FakeProvider(["A vendor does the hostel laundry twice a week [1]."])
    monkeypatch.setitem(gateway.PROVIDERS, "fake", lambda: provider)
    question = "hostel laundry vendor"

    first = await events_of(question)
    again = await events_of(question)
    await retire_document(engine, doc_id, "test", "wrong file")
    await delete_versions(engine, [version_id])
    after = await events_of(question)

    # Only a call that writes an answer is shown the passage.
    written = [call for call in provider.calls if any(PASSAGE in part.content for part in call)]
    assert again["final"]["citations"] == first["final"]["citations"]
    assert after["final"]["status"] == "not_found" and len(written) == 1
