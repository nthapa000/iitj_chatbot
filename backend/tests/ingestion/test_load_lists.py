"""Tests for filling the list table from documents that are already stored. Numbers invented."""

import pytest
from sqlalchemy import text

from app.corpus.public import (
    FetchedFile,
    SourceEntry,
    find_listed,
    number_key,
    record_fetch,
    record_parse,
    upsert_sources,
)
from ingestion.objectstore import LocalObjectStore
from ingestion.parser.tree import Block, DocumentTree
from scripts.load_lists import load_lists

SOURCE = SourceEntry(
    source_id="academics",
    base_url="https://iitj.ac.in/academics/en/",
    office="academics",
    crawl_plan="pages",
    seeds=["notices"],
    authority_default=1,
)
NUMBER = "IITJ-RL-Ph.D.-CS-999"


@pytest.fixture
async def stored(engine, tmp_path):
    async with engine.begin() as connection:
        await connection.execute(text("truncate sources cascade"))
    await upsert_sources(engine, [SOURCE])
    store = LocalObjectStore(tmp_path)
    url = "https://iitj.ac.in/notices/a.pdf"
    file = FetchedFile(url, "Shortlist", "notice", "a" * 64, "raw/a", *[None] * 3)
    version_id = (await record_fetch(engine, SOURCE, file)).version_id
    tree = DocumentTree(blocks=[Block(type="para", text=NUMBER)], method="mineru", quality=1)
    uri = store.put_parsed(tree.model_dump_json().encode(), "a" * 64, "mineru")
    await record_parse(engine, version_id, stage={"status": "done", "parsed_uri": uri})
    async with engine.begin() as connection:  # as the clean stage leaves an indexed version
        await connection.execute(text("update document_versions set text_sha256 = 'x'"))
    return store


async def test_stored_lists_are_loaded_and_loading_again_changes_nothing(engine, stored):
    assert await load_lists(engine, stored) == (1, 1)
    assert await load_lists(engine, stored) == (1, 1)

    [found] = await find_listed(engine, number_key(NUMBER))
    assert found.title == "Shortlist"
