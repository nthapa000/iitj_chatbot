"""Tests for recording fetched files: a new hash is a new version, the same hash is not (G3, G4)."""

import pytest
from sqlalchemy import text

from app.corpus.public import (
    FetchedFile,
    SourceEntry,
    get_crawl_state,
    record_fetch,
    upsert_sources,
)

URL = "https://iitj.ac.in/academics/en/regulations"
SOURCE = SourceEntry(
    source_id="academics",
    base_url="https://iitj.ac.in/academics/en/",
    office="academics",
    crawl_plan="pages",
    seeds=["regulations"],
    authority_default=2,
)


# A fetched file with the given hash letter, for short tests.
def fetched(letter: str = "a", etag: str | None = '"v1"') -> FetchedFile:
    return FetchedFile(
        url=URL,
        title="Regulations",
        doc_type="office_page",
        sha256=letter * 64,
        raw_uri=f"raw/{letter * 64}.html",
        published=None,
        etag=etag,
        last_modified="Wed, 01 Jan 2025 00:00:00 GMT",
    )


@pytest.fixture
async def seeded(engine):
    await upsert_sources(engine, [SOURCE])
    return engine


async def count(engine, table: str) -> int:
    async with engine.connect() as connection:
        return (await connection.execute(text(f"select count(*) from {table}"))).scalar_one()


async def test_unknown_url_has_no_crawl_state(seeded):
    assert await get_crawl_state(seeded, URL) is None


async def test_first_fetch_creates_a_document_and_a_current_version(seeded):
    result = await record_fetch(seeded, SOURCE, fetched())
    assert result.is_new is True
    assert await count(seeded, "documents") == 1
    assert await count(seeded, "document_versions") == 1
    state = await get_crawl_state(seeded, URL)
    assert state.version_id == result.version_id
    assert state.etag == '"v1"'
    assert state.last_modified == "Wed, 01 Jan 2025 00:00:00 GMT"
    assert state.sha256 == "a" * 64


async def test_same_hash_twice_changes_nothing_but_the_stored_etag(seeded):
    first = await record_fetch(seeded, SOURCE, fetched())
    second = await record_fetch(seeded, SOURCE, fetched(etag='"v2"'))
    assert second.is_new is False
    assert second.version_id == first.version_id
    assert await count(seeded, "document_versions") == 1
    assert (await get_crawl_state(seeded, URL)).etag == '"v2"'


async def test_new_hash_adds_a_version_and_keeps_the_old_one(seeded):
    first = await record_fetch(seeded, SOURCE, fetched("a"))
    second = await record_fetch(seeded, SOURCE, fetched("b"))
    assert second.is_new is True
    assert second.version_id != first.version_id
    assert await count(seeded, "documents") == 1
    assert await count(seeded, "document_versions") == 2
    assert (await get_crawl_state(seeded, URL)).sha256 == "b" * 64


async def test_document_gets_source_authority_and_office(seeded):
    await record_fetch(seeded, SOURCE, fetched())
    async with seeded.connect() as connection:
        row = (
            await connection.execute(
                text("select source_id, authority, owner_office, canonical_url from documents")
            )
        ).one()
    assert tuple(row) == ("academics", 2, "academics", URL)
