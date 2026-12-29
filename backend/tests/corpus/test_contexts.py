"""Small to big: each found passage with its neighbours, and what a citation shows (PR 5.2.1)."""

from uuid import UUID

import pytest
from sqlalchemy import text

from app.corpus.public import (
    Chunk,
    FetchedFile,
    SourceEntry,
    get_contexts,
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
FIRST, SECOND, THIRD, TABLE, ROW, LATE_ROW = (UUID(int=number) for number in range(1, 7))


def chunk(chunk_id: UUID, words: str, **fields) -> Chunk:
    given = {"kind": "clause", "section_path": ["6 Attendance", "6.3"], "page": 2, "tokens": 100}
    return Chunk(chunk_id=chunk_id, text=words, context_header="Rules.", **(given | fields))


# Three clauses under one heading, linked in reading order, and a table with one row.
def document() -> list[Chunk]:
    group = {"parent_id": FIRST}
    return [
        chunk(FIRST, "one", next_id=SECOND, **group),
        chunk(SECOND, "two", prev_id=FIRST, next_id=THIRD, page=3, **group),
        chunk(THIRD, "three", prev_id=SECOND, **group),
        chunk(TABLE, "whole table", kind="table", section_path=["Fees"]),
        chunk(ROW, "one row", kind="table_row", parent_id=TABLE, section_path=["Fees"]),
        # A row of a later piece of a long table: its parent is the first piece.
        chunk(LATE_ROW, "row 75", kind="table_row", parent_id=TABLE, section_path=["Fees"]),
    ]


@pytest.fixture
async def version(engine) -> str:
    await upsert_sources(engine, [SOURCE])
    url = "https://iitj.ac.in/a.pdf"
    file = FetchedFile(url, "a", "regulation", "a" * 64, "raw/a", *[None] * 3)
    version_id = (await record_fetch(engine, SOURCE, file)).version_id
    await replace_chunks(engine, version_id, document())
    return version_id


async def test_a_clause_comes_with_the_others_of_its_heading(engine, version):
    found = (await get_contexts(engine, [SECOND], max_tokens=1200))[0]

    assert found.text == "Rules.\none\ntwo\nthree"
    assert found.covers == {FIRST, SECOND, THIRD}
    # The citation points at the passage that was found, not at the start of the group.
    assert (found.page, found.section) == (3, "6 Attendance > 6.3")
    assert found.url == "https://iitj.ac.in/a.pdf" and found.title


async def test_a_group_over_the_budget_leaves_the_passage_alone(engine, version):
    found = (await get_contexts(engine, [SECOND], max_tokens=250))[0]

    assert found.text == "Rules.\ntwo" and found.covers == {SECOND}


async def test_a_table_row_comes_as_its_table(engine, version):
    found = (await get_contexts(engine, [ROW], max_tokens=1200))[0]

    assert found.text == "Rules.\none row\nwhole table" and found.covers == {ROW, TABLE}


async def test_an_unknown_or_retired_passage_is_not_handed_out(engine, version):
    assert await get_contexts(engine, [UUID(int=99)], max_tokens=1200) == []
    async with engine.begin() as connection:
        await connection.execute(text("update document_versions set status = 'retired'"))

    assert await get_contexts(engine, [FIRST], max_tokens=1200) == []


# The row that matched must be in the text, even when its table starts in another chunk.
async def test_a_row_is_read_even_when_the_table_piece_above_it_lacks_it(engine, version):
    (found,) = await get_contexts(engine, [LATE_ROW], max_tokens=1200)

    assert found.text == "Rules.\nrow 75\nwhole table"


async def test_a_table_is_sent_once(engine, version):
    first, second = await get_contexts(engine, [ROW, LATE_ROW, TABLE], max_tokens=1200)

    assert first.text == "Rules.\none row\nwhole table"
    assert second.text == "Rules.\nrow 75"


async def test_a_passage_already_read_is_not_repeated(engine, version):
    found = await get_contexts(engine, [SECOND, FIRST, THIRD], max_tokens=1200)

    assert [passage.chunk_id for passage in found] == [SECOND]


# A chunk left out of the index leaves a gap; what follows it must keep its own words.
async def test_a_chunk_after_a_gap_in_its_group_keeps_its_own_words(engine, version):
    await replace_chunks(engine, version, [c for c in document() if c.chunk_id != SECOND])

    found = (await get_contexts(engine, [THIRD], max_tokens=1200))[0]

    assert found.text == "Rules.\nthree" and found.covers == {THIRD}
