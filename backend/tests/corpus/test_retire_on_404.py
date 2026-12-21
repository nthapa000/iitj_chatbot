"""Tests for retiring a document after its URL is gone on two crawls (no deletes)."""

import pytest
from sqlalchemy import text

from app.corpus.public import (
    FetchedFile,
    SourceEntry,
    record_fetch,
    record_not_found,
    upsert_sources,
)

URL = "https://iitj.ac.in/office-of-academics/en/old-page"
SOURCE = SourceEntry(
    source_id="academics",
    base_url="https://iitj.ac.in/office-of-academics/en/",
    office="academics",
    crawl_plan="pages",
    seeds=["old-page"],
    authority_default=2,
)


# A fetched file with the given hash letter, for short tests.
def fetched(letter: str) -> FetchedFile:
    return FetchedFile(
        url=URL,
        title="Old page",
        doc_type="office_page",
        sha256=letter * 64,
        raw_uri=f"raw/{letter * 64}.html",
        published=None,
        etag=None,
        last_modified=None,
    )


@pytest.fixture
async def seeded(engine):
    await upsert_sources(engine, [SOURCE])
    return engine


async def statuses(engine) -> list[str]:
    async with engine.connect() as connection:
        rows = await connection.execute(
            text("select status from document_versions order by version_id")
        )
        return [row[0] for row in rows]


async def test_first_404_is_counted_and_the_second_retires_every_version(seeded):
    await record_fetch(seeded, SOURCE, fetched("a"))
    await record_fetch(seeded, SOURCE, fetched("b"))
    first = await record_not_found(seeded, URL)
    assert (first.count, first.retired) == (1, False)
    assert await statuses(seeded) == ["current", "current"]
    second = await record_not_found(seeded, URL)
    assert (second.count, second.retired) == (2, True)
    assert await statuses(seeded) == ["retired", "retired"]  # both rows are still there


async def test_a_good_fetch_between_two_404s_resets_the_count(seeded):
    await record_fetch(seeded, SOURCE, fetched("a"))
    await record_not_found(seeded, URL)
    await record_fetch(seeded, SOURCE, fetched("a"))
    again = await record_not_found(seeded, URL)
    assert (again.count, again.retired) == (1, False)


async def test_404_for_an_unknown_url_does_nothing(seeded):
    result = await record_not_found(seeded, "https://iitj.ac.in/never/seen")
    assert (result.count, result.retired) == (0, False)
