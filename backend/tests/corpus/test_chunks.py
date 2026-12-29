"""Tests for storing the chunks of a version."""

from uuid import UUID

import pytest
from sqlalchemy import text

from app.corpus.public import (
    Chunk,
    FetchedFile,
    SourceEntry,
    get_passages,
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
FIRST, SECOND, THIRD = (UUID(int=number) for number in (1, 2, 3))


def chunk(chunk_id: UUID, words: str, **fields) -> Chunk:
    given = {"kind": "clause", "section_path": ["6 Evaluation"], "page": 2, "tokens": 3} | fields
    return Chunk(chunk_id=chunk_id, text=words, context_header="Rules. Section 6.", **given)


@pytest.fixture
async def version(engine) -> str:
    await upsert_sources(engine, [SOURCE])
    file = FetchedFile("https://iitj.ac.in/a.pdf", "a", "notice", "a" * 64, "raw/a", *[None] * 3)
    return (await record_fetch(engine, SOURCE, file)).version_id


async def stored(engine) -> list[tuple]:
    query = text("select chunk_id, text, prev_id, next_id, parent_id from chunks order by text")
    async with engine.connect() as connection:
        return [tuple(row) for row in await connection.execute(query)]


async def test_chunks_are_stored_with_their_links(engine, version):
    pair = [
        chunk(FIRST, "one", next_id=SECOND, parent_id=FIRST, bbox=[0.1, 0.2, 0.3, 0.4]),
        chunk(SECOND, "two", prev_id=FIRST, parent_id=FIRST),
    ]
    await replace_chunks(engine, version, pair)
    assert await stored(engine) == [
        (FIRST, "one", None, SECOND, FIRST),
        (SECOND, "two", FIRST, None, FIRST),
    ]


async def test_storing_again_changes_nothing_and_a_new_cut_replaces_the_old(engine, version):
    await replace_chunks(engine, version, [chunk(FIRST, "one"), chunk(SECOND, "two")])
    await replace_chunks(engine, version, [chunk(FIRST, "one"), chunk(SECOND, "two")])
    assert len(await stored(engine)) == 2
    await replace_chunks(engine, version, [chunk(THIRD, "three")])
    assert [row[1] for row in await stored(engine)] == ["three"]
    await replace_chunks(engine, version, [])
    assert await stored(engine) == []


# The reranker and the answer read what was indexed: the header and the passage.
async def test_passages_come_with_their_document_and_header(engine, version):
    await replace_chunks(engine, version, [chunk(FIRST, "one")])

    found = await get_passages(engine, [FIRST, SECOND])

    assert list(found) == [FIRST]
    assert found[FIRST][1] == "Rules. Section 6.\none"
    assert version.startswith(found[FIRST][0])


# Search filters on the status copied into the index, which can lag behind a retire.
async def test_a_retired_passage_is_not_handed_out(engine, version):
    await replace_chunks(engine, version, [chunk(FIRST, "one")])
    async with engine.begin() as connection:
        await connection.execute(text("update document_versions set status = 'retired'"))

    assert await get_passages(engine, [FIRST]) == {}
