"""Tests for which stored versions belong in the index: each text once, newest content, English."""

import asyncio

import pytest
from sqlalchemy import text

from app.corpus.public import (
    FetchedFile,
    SourceEntry,
    indexable_versions,
    record_clean,
    record_fetch,
    record_not_found,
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
FEES = "https://iitj.ac.in/academics/en/fees"


# Store and clean one page. The text stands for its hash; None means that it has no content.
@pytest.fixture
async def save(engine):
    await upsert_sources(engine, [SOURCE])
    count = 0

    async def _save(url: str, content: str | None, reason: str | None = None) -> str:
        nonlocal count
        count += 1
        # The version id holds the first 12 characters of the hash, so the count comes first.
        sha256 = f"{count:012x}".ljust(64, "0")
        file = FetchedFile(url, "Fees", "office_page", sha256, f"raw/{sha256}.html", *[None] * 3)
        version_id = (await record_fetch(engine, SOURCE, file)).version_id
        await record_clean(engine, version_id, text_sha256=content, skip_reason=reason)
        return version_id

    return _save


async def status_of(engine, version_id: str) -> str:
    query = text("select status from document_versions where version_id = :id")
    async with engine.connect() as connection:
        return (await connection.execute(query, {"id": version_id})).scalar_one()


# The 2019 regulations are stored at nine addresses; the oldest is called "bioreg".
async def test_the_same_text_is_indexed_once_at_its_newest_address_on_the_main_site(engine, save):
    await save("https://intranet.iitj.ac.in/acad/09-2026/a.pdf", "text")
    await save("https://iitj.ac.in/PageImages/Gallery/12-2024/bioreg.pdf", "text")
    await save("https://www.iitj.ac.in/PageImages/Gallery/07-2025/regulations.pdf", "text")
    best = await save("https://iitj.ac.in/PageImages/Gallery/07-2025/regulations.pdf", "text")
    other = await save("https://iitj.ac.in/PageImages/Gallery/01-2026/circular-2026.pdf", "other")
    assert await indexable_versions(engine) == {best, other}


# A new visit changes the bytes of a page nearly always, and its text almost never.
async def test_an_unchanged_text_keeps_the_version_that_is_already_indexed(engine, save):
    first = await save(FEES, "2025 fees")
    again = await save(FEES, "2025 fees")
    assert await indexable_versions(engine) == {first}
    assert await status_of(engine, again) == "current"


async def test_a_changed_text_supersedes_the_older_one_at_every_spelling_of_the_address(
    engine, save
):
    old = await save("https://www.iitj.ac.in/Academics/en/Fees/", "2025 fees")
    new = await save(FEES, "2026 fees")
    assert await indexable_versions(engine) == {new}
    assert await status_of(engine, old) == "superseded"


async def test_a_text_that_comes_back_is_current_again(engine, save):
    first = await save(FEES, "2025 fees")
    await save(FEES, "2026 fees")
    await save(FEES, "2025 fees")
    assert await indexable_versions(engine) == {first}


async def test_an_error_page_never_replaces_the_content(engine, save):
    good = await save(FEES, "2025 fees")
    await save(FEES, None, "error_page")
    assert await indexable_versions(engine) == {good}


async def test_a_hindi_page_is_indexed_only_without_an_english_text(engine, save):
    hindi = await save("https://www.iitj.ac.in/Academics/hi/fees", "hindi text")
    assert await indexable_versions(engine) == {hindi}
    english = await save(FEES, "english text")
    assert await indexable_versions(engine) == {english}


async def test_an_excluded_address_does_not_hide_the_same_file_elsewhere(engine, save):
    await save("https://iitj.ac.in/a.pdf", "curriculum", "excluded")
    good = await save("https://iitj.ac.in/PageImages/Gallery/01-2025/curriculum.pdf", "curriculum")
    assert await indexable_versions(engine) == {good}


async def test_when_the_indexed_copy_is_retired_the_next_copy_takes_over(engine, save):
    await save(FEES, "2025 fees")
    copy = await save("https://iitj.ac.in/academics/en/fees-old-address", "2025 fees")
    for _ in range(2):
        await record_not_found(engine, FEES)
    assert await indexable_versions(engine) == {copy}
    await record_clean(engine, copy, text_sha256="2025 fees", skip_reason=None)
    assert await indexable_versions(engine) == {copy}


# The clean job waits for the row that is being retired, and must then see the new status.
async def test_a_retirement_at_the_same_moment_is_not_overwritten(engine, save):
    old = await save("https://www.iitj.ac.in/academics/en/fees", "2025 fees")
    retire = text("update document_versions set status = 'retired' where version_id = :id")
    async with engine.connect() as connection:
        await connection.execute(retire, {"id": old})
        cleaning = asyncio.create_task(save(FEES, "2026 fees"))
        await asyncio.sleep(0.5)
        assert not cleaning.done()
        await connection.commit()
    await cleaning
    assert await status_of(engine, old) == "retired"


async def test_cleaning_twice_changes_nothing(engine, save):
    old, new = await save(FEES, "2025 fees"), await save(FEES, "2026 fees")
    for version_id, content in ((new, "2026 fees"), (old, "2025 fees")):
        await record_clean(engine, version_id, text_sha256=content, skip_reason=None)
    assert await indexable_versions(engine) == {new}
    assert await status_of(engine, old) == "superseded"
