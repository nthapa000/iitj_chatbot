"""Tests for the clean stage: text hash, skip reason and safe repeats."""

from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import text

from app.corpus.public import (
    FetchedFile,
    RegisterEntry,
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
RULE_TEXT = ["Regulations for B.Tech. Programs", "For Students enrolled from July 2030 onwards"]
REGISTER = [
    RegisterEntry(
        id="branch-change",
        page="iitj.ac.in/bachelor-of-technology/en/branch-change",
        doc_type="amendment",
        title="Branch change of students admitted in 2030",
        programs=["BTech"],
        enrolled_from=203007,
        effective_from=date(2030, 7, 1),
        quotes=["CGPA of 8.5", "Branch Change"],
        source="https://iitj.ac.in/x",
    ),
    RegisterEntry(
        id="circular-90",
        sha256="9" * 64,
        doc_type="amendment",
        title="Circular 90",
        programs=["PhD"],
        quotes=["with effect from Academic Year 2030-31"],
        source="https://iitj.ac.in/x",
    ),
    RegisterEntry(
        id="calendar",
        sha256="8" * 64,
        doc_type="calendar",
        title="Calendar",
        mode=["executive"],
        quotes=["Academic Calendar for Executive Students"],
        source="https://iitj.ac.in/x",
    ),
]
RULE = "The tuition fee is due in the first week of July."


@pytest.fixture
async def clean(engine, tmp_path):
    async with engine.begin() as connection:
        await connection.execute(text("truncate sources cascade"))
    await upsert_sources(engine, [SOURCE])
    store = LocalObjectStore(tmp_path)
    handler = make_clean_handler(engine, store, EXCLUSIONS, REGISTER)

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
    handler = make_clean_handler(engine, LocalObjectStore(tmp_path), EXCLUSIONS, [])
    with pytest.raises(LookupError):
        await handler(queue.Job(1, "clean", "doc_missing-1", None, 1))


BRANCH_CHANGE = "https://www.iitj.ac.in/Bachelor-of-Technology/en/Branch-Change"


async def labels_in_db(engine, version_id: str) -> tuple:
    query = text(
        "select d.title, d.doc_type, d.authority, v.effective_from, v.applies_to, v.skip_reason "
        "from document_versions v join documents d using (doc_id) where version_id = :id"
    )
    async with engine.connect() as connection:
        return tuple((await connection.execute(query, {"id": version_id})).one())


async def test_a_page_in_the_register_gets_its_students(engine, clean):
    lines = ["Bachelor of Technology", "Branch Change", "You need a CGPA of  8.5 to change."]
    version_id = await clean(BRANCH_CHANGE, lines)
    title, doc_type, authority, effective, applies_to, reason = await labels_in_db(
        engine, version_id
    )
    assert (title, doc_type, authority) == (REGISTER[0].title, "amendment", 1)
    assert (effective, reason) == (date(2030, 7, 1), None)
    assert applies_to["programs"] == ["BTech"]
    assert (applies_to["enrolled_from"], applies_to["enrolled_to"]) == (203007, None)


async def test_a_page_in_the_register_that_changed_waits_for_review(engine, clean):
    lines = ["Bachelor of Technology", "Branch Change", "You need a CGPA of 9.0 to change."]
    version_id = await clean(BRANCH_CHANGE, lines)
    assert (await labels_in_db(engine, version_id))[-2:] == (None, "needs_review")
    assert await indexable_versions(engine) == set()


async def test_every_quote_of_a_page_must_still_be_there(engine, clean):
    version_id = await clean(
        BRANCH_CHANGE,
        ["Bachelor of Technology", "Registration", "You need a CGPA of 8.5 to change."],
    )
    assert (await labels_in_db(engine, version_id))[-2:] == (None, "needs_review")


# The real Hindi page holds the rule in English as well, so it would pass the check of the quotes
# and keep an old rule alive when the English page changes.
async def test_the_hindi_copy_of_a_page_in_the_register_is_never_indexed(engine, clean):
    await clean(
        BRANCH_CHANGE, ["Bachelor of Technology", "Branch Change", "You need a CGPA of 9.0."]
    )
    hindi = await clean(
        BRANCH_CHANGE.replace("/en/", "/hi/"),
        ["प्रौद्योगिकी स्नातक", "शाखा परिवर्तन", "Branch Change: you need a CGPA of 8.5."],
    )
    assert (await labels_in_db(engine, hindi))[-1] == "needs_review"
    assert await indexable_versions(engine) == set()


@pytest.mark.parametrize(
    "text",
    [
        "This holds with effect from Academic  Year 2030-31.",
        "Academic Calendar for Executive Students",
    ],
)
async def test_a_new_upload_of_a_document_in_the_register_waits_for_review(engine, clean, text):
    version_id = await clean("https://iitj.ac.in/upload.pdf", ["CORRECTED", text], "mineru")
    assert (await labels_in_db(engine, version_id))[-2:] == (None, "needs_review")


async def test_an_amendment_published_as_a_web_page_waits_for_review(engine, clean):
    lines = [*TITLE, "This holds with effect from Academic Year 2030-31."]
    assert (await labels_in_db(engine, await clean(FEES, lines)))[-1] == "needs_review"


# The page with the links to all calendars names each of them.
async def test_a_page_that_names_a_document_of_the_register_is_indexed(engine, clean):
    lines = [*TITLE, "Academic Calendar for Executive Students", RULE]
    version_id = await clean(FEES, lines)
    assert await indexable_versions(engine) == {version_id}


async def test_a_regulation_that_is_not_in_the_register_waits_for_review(engine, clean):
    version_id = await clean("https://iitj.ac.in/new.pdf", RULE_TEXT, "mineru")
    labels = await labels_in_db(engine, version_id)
    assert (labels[1], *labels[-2:]) == ("regulation", None, "needs_review")
    assert await indexable_versions(engine) == set()


async def test_another_document_is_labelled_and_is_for_everyone(engine, clean):
    version_id = await clean(FEES, [*TITLE, RULE])
    assert await labels_in_db(engine, version_id) == (
        "Fees | Office of Academics", "fee", 1, None, None, None,
    )  # fmt: skip
