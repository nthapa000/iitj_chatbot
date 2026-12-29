"""The kill switch and the pin (FR12, PR 2.6.6)."""

import pytest
from sqlalchemy import text

from app.corpus.public import (
    FetchedFile,
    SourceEntry,
    indexable_versions,
    pin_document,
    record_clean,
    record_fetch,
    retire_document,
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
async def add(engine):
    await upsert_sources(engine, [SOURCE])
    async with engine.begin() as connection:
        await connection.execute(text("truncate audit_log, retire_overrides"))

    async def _add(name: str, said: str, stored: str = "") -> str:
        url = f"https://iitj.ac.in/{name}.pdf"
        sha = (stored or name).ljust(64, "0")
        file = FetchedFile(url, name, "notice", sha, f"raw/{name}", *[None] * 3)
        version_id = (await record_fetch(engine, SOURCE, file)).version_id
        await record_clean(engine, version_id, text_sha256=said, skip_reason=None)
        return version_id

    return _add


async def rows(engine, statement: str) -> list[tuple]:
    async with engine.connect() as connection:
        return [tuple(row) for row in await connection.execute(text(statement))]


async def doc_of(engine, version_id: str) -> str:
    found = await rows(
        engine, f"select doc_id from document_versions where version_id = '{version_id}'"
    )
    return found[0][0]


# A wrong document must not come back through a copy of it stored under another address.
async def test_retiring_a_document_retires_every_copy_of_its_text(engine, add):
    wrong, copy, other = await add("a", "same"), await add("b", "same"), await add("c", "else")

    retired = await retire_document(engine, await doc_of(engine, wrong), "admin", "wrong amounts")

    assert sorted(retired) == sorted([wrong, copy])
    status = dict(await rows(engine, "select version_id, status from document_versions"))
    assert (status[wrong], status[copy], status[other]) == ("retired", "retired", "current")


async def test_retiring_is_written_down_with_who_and_why(engine, add):
    version_id = await add("a", "same")
    doc_id = await doc_of(engine, version_id)

    await retire_document(engine, doc_id, "admin", "wrong amounts")

    overrides = await rows(engine, "select doc_id, action, by_admin, reason from retire_overrides")
    assert overrides == [(doc_id, "retire", "admin", "wrong amounts")]
    audit = await rows(engine, "select actor, action, target, after from audit_log")
    assert audit == [
        ("admin", "retire", doc_id, {"reason": "wrong amounts", "versions": [version_id]})
    ]


async def test_an_unknown_document_is_refused(engine, add):
    with pytest.raises(LookupError):
        await retire_document(engine, "doc_nothing", "admin", "x")
    with pytest.raises(LookupError):
        await pin_document(engine, "doc_nothing", "admin", "x")


async def test_a_pin_is_recorded_and_changes_no_version(engine, add):
    doc_id = await doc_of(engine, await add("a", "same"))

    await pin_document(engine, doc_id, "admin", "deadline on Friday")

    assert await rows(engine, "select action from retire_overrides") == [("pin",)]
    assert await rows(engine, "select status from document_versions") == [("current",)]


# The next crawl gets the same words in other bytes, or another address carries them.
async def test_a_retired_text_does_not_come_back_with_a_later_crawl(engine, add):
    wrong = await add("a", "same")
    await retire_document(engine, await doc_of(engine, wrong), "admin", "wrong amounts")

    await add("a", "same", stored="new bytes")
    await add("b", "same")

    assert await indexable_versions(engine) == set()


async def test_a_corrected_text_of_a_retired_page_is_indexed_again(engine, add):
    wrong = await add("a", "same")
    await retire_document(engine, await doc_of(engine, wrong), "admin", "wrong amounts")

    corrected = await add("a", "right", stored="new bytes")

    assert await indexable_versions(engine) == {corrected}


# The Hindi page says the same thing, so it must not stand in for the retired English one.
async def test_retiring_an_english_page_does_not_bring_in_its_hindi_copy(engine, add):
    english = await add("en/fees", "english")
    await add("hi/fees", "hindi")

    await retire_document(engine, await doc_of(engine, english), "admin", "wrong amounts")

    assert await indexable_versions(engine) == set()
