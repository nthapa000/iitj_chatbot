"""Tests for the clean stage: text hash, skip reason and safe repeats."""

from pathlib import Path

import pytest
from sqlalchemy import text

from app.corpus.public import (
    FetchedFile,
    SourceEntry,
    indexable_versions,
    load_exclusions,
    record_fetch,
    record_parse,
    upsert_sources,
)
from ingestion.clean.handler import make_clean_handler
from ingestion.jobs import queue
from ingestion.objectstore import LocalObjectStore
from ingestion.parser.tree import Block, DocumentTree

EXCLUSIONS = load_exclusions(Path(__file__).parents[4] / "data" / "sources" / "exclusions.yaml")
SOURCE = SourceEntry(
    source_id="academics",
    base_url="https://iitj.ac.in/academics/en/",
    office="academics",
    crawl_plan="pages",
    seeds=["fees"],
    authority_default=1,
)
FEES = "https://iitj.ac.in/academics/en/fees"
TITLE = ["Office of Academics", "Fees"]
RULE = "The tuition fee is due in the first week of July."


@pytest.fixture
async def clean(engine, tmp_path):
    async with engine.begin() as connection:
        await connection.execute(text("truncate sources cascade"))
    await upsert_sources(engine, [SOURCE])
    store = LocalObjectStore(tmp_path)
    handler = make_clean_handler(engine, store, EXCLUSIONS)

    # Store a parsed document like the stages before do, then clean it `times` times.
    async def _clean(url: str, texts: list[str] | None, method: str = "html", times: int = 1):
        key = store.put(f"{url}{texts}".encode(), "html" if method == "html" else "pdf")
        sha256 = key.removeprefix("raw/").split(".")[0]
        file = FetchedFile(url, "Fees", "office_page", sha256, key, *[None] * 3)
        version_id = (await record_fetch(engine, SOURCE, file)).version_id
        stage = {"status": "needs_review"}
        if texts is not None:
            blocks = [Block(type="para", text=line) for line in texts]
            tree = DocumentTree(blocks=blocks, method=method, quality=1.0)
            uri = store.put_parsed(tree.model_dump_json().encode(), sha256, method)
            stage = {"status": "done", "parsed_uri": uri}
        await record_parse(engine, version_id, stage=stage)
        for _ in range(times):
            await handler(queue.Job(1, "clean", version_id, None, 1))
        return version_id

    return _clean


async def facts_of(engine, version_id: str) -> tuple:
    query = text(
        "select text_sha256, skip_reason, stage_status -> 'clean' ->> 'status' "
        "from document_versions where version_id = :id"
    )
    async with engine.connect() as connection:
        return tuple((await connection.execute(query, {"id": version_id})).one())


async def test_a_new_date_line_or_other_spacing_gives_the_same_text(engine, clean):
    first = await clean(FEES, [*TITLE, RULE, "Last Updated : 16 Dec 2026"])
    again = await clean(FEES, [*TITLE, RULE.replace(" ", "  "), "Last Updated : 19 Dec 2026"])
    assert (await facts_of(engine, first))[0] == (await facts_of(engine, again))[0]
    assert await indexable_versions(engine) == {first}


async def test_one_other_digit_makes_another_document(engine, clean):
    long_text = "The fee of semester one is Rs 45,000. " * 10
    a = await clean("https://iitj.ac.in/a.pdf", [long_text], "mineru")
    b = await clean("https://iitj.ac.in/b.pdf", [long_text.replace("45", "46", 1)], "mineru")
    assert await indexable_versions(engine) == {a, b}


# Posters and forms with only a few readable words can be alike in text and differ in the picture.
async def test_files_with_very_little_text_are_never_merged(engine, clean):
    a = await clean("https://iitj.ac.in/a.pdf", ["Notice of the office, see the image"], "mineru")
    b = await clean("https://iitj.ac.in/b.pdf", ["Notice of the office, see  the image"], "mineru")
    assert await indexable_versions(engine) == {a, b}


async def test_a_page_without_content_keeps_the_reason_and_no_text(engine, clean):
    version_id = await clean(FEES, [*TITLE, "Data Not Available"])
    assert await facts_of(engine, version_id) == (None, "error_page", "done")


async def test_an_excluded_document_keeps_its_text_for_the_comparison(engine, clean):
    version_id = await clean("https://old.iitj.ac.in/rules.html", [RULE])
    text_sha256, reason, _ = await facts_of(engine, version_id)
    assert (len(text_sha256), reason) == (64, "excluded")


async def test_a_document_that_waits_for_review_is_not_indexed(engine, clean):
    version_id = await clean(FEES, None)
    assert await facts_of(engine, version_id) == (None, "not_parsed", "done")


async def test_cleaning_again_changes_nothing(engine, clean):
    once = await clean(FEES, [*TITLE, RULE])
    before = await facts_of(engine, once)
    assert await clean(FEES, [*TITLE, RULE], times=3) == once
    assert await facts_of(engine, once) == before
    assert await indexable_versions(engine) == {once}


async def test_an_unknown_version_fails_the_job(engine, tmp_path):
    handler = make_clean_handler(engine, LocalObjectStore(tmp_path), EXCLUSIONS)
    with pytest.raises(LookupError):
        await handler(queue.Job(1, "clean", "doc_missing-1", None, 1))
