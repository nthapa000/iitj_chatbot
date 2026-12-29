"""Fixtures for the indexing tests: versions with chunks in an empty corpus and index."""

import pytest
from sqlalchemy import text

from app.corpus.public import (
    Chunk,
    FetchedFile,
    SourceEntry,
    record_clean,
    record_fetch,
    replace_chunks,
    upsert_sources,
)

SOURCE = SourceEntry(
    source_id="academics",
    base_url="https://iitj.ac.in/academics/en/",
    office="academics",
    crawl_plan="pages",
    seeds=["fees"],
    authority_default=1,
)


@pytest.fixture
async def corpus(engine):
    async with engine.begin() as connection:
        await connection.execute(text("truncate sources, index_versions cascade"))
    await upsert_sources(engine, [SOURCE])

    # A stored, cleaned page with these chunks (or not chunked yet); returns its version id.
    async def _add(name: str, chunks: list[Chunk] | None) -> str:
        url = f"https://iitj.ac.in/academics/en/{name}"
        file = FetchedFile(url, name, "fee", name.ljust(64, "0"), f"raw/{name}", *[None] * 3)
        version_id = (await record_fetch(engine, SOURCE, file)).version_id
        await record_clean(engine, version_id, text_sha256=name, skip_reason=None)
        if chunks is not None:
            await replace_chunks(engine, version_id, chunks)
        return version_id

    return _add
