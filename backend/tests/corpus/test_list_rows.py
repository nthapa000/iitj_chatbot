"""Tests for the rows of published lists: hashes only, and only from lists that are on the site."""

import pytest
from sqlalchemy import text

from app.corpus.public import (
    FetchedFile,
    ListRow,
    SourceEntry,
    find_listed,
    lists_loaded,
    number_key,
    record_fetch,
    record_not_found,
    replace_list_rows,
    retire_document,
    upsert_sources,
)

SOURCE = SourceEntry(
    source_id="academics",
    base_url="https://iitj.ac.in/academics/en/",
    office="academics",
    crawl_plan="pages",
    seeds=["notices"],
    authority_default=1,
)
URL = "https://iitj.ac.in/notices/shortlist.pdf"
KEY = number_key("IITJ-RL-Ph.D.-CS-999")


@pytest.fixture
async def listed(engine):
    await upsert_sources(engine, [SOURCE])
    file = FetchedFile(URL, "Shortlisted candidates", "notice", "a" * 64, "raw/a", *[None] * 3)
    saved = await record_fetch(engine, SOURCE, file)
    await replace_list_rows(engine, saved.version_id, [ListRow(KEY, 2, "selected", True)])
    return saved


async def count(engine) -> int:
    async with engine.connect() as connection:
        return (await connection.execute(text("select count(*) from list_rows"))).scalar_one()


@pytest.mark.parametrize(
    "written", ["IITJ-RL-Ph.D.-CS-999", "iitj rl phd cs 999", "IITJRLPHDCS999"]
)
def test_spaces_case_and_dashes_do_not_change_the_key(written: str) -> None:
    assert number_key(written) == KEY


def test_the_row_number_in_front_of_an_application_number_is_dropped() -> None:
    assert number_key("12025010199999") == number_key("2025010199999")


def test_one_digit_more_or_less_is_another_number() -> None:
    assert number_key("IITJ-RL-Ph.D.-CS-9999") != KEY


async def test_a_listed_number_is_found_with_its_document(engine, listed):
    [found] = await find_listed(engine, KEY)

    assert (found.title, found.page, found.url) == ("Shortlisted candidates", 2, URL)
    assert (found.status, found.verified, found.published) == ("selected", True, None)


async def test_the_table_holds_no_number_and_no_name(engine, listed):
    async with engine.connect() as connection:
        rows = (await connection.execute(text("select * from list_rows"))).mappings().all()

    assert set(rows[0]) == {"version_id", "key_hash", "page", "status", "verified"}
    assert "999" not in rows[0]["status"] and rows[0]["key_hash"] == KEY


async def test_storing_again_replaces_the_rows(engine, listed):
    await replace_list_rows(engine, listed.version_id, [ListRow(KEY, 3, None, False)])

    [found] = await find_listed(engine, KEY)

    assert (found.page, await count(engine)) == (3, 1)


async def test_a_list_that_left_the_site_is_removed(engine, listed):
    await record_not_found(engine, URL)
    await record_not_found(engine, URL)

    assert await find_listed(engine, KEY) == [] and await count(engine) == 0


async def test_a_retired_list_is_removed(engine, listed):
    await retire_document(engine, listed.doc_id, "owner", "wrong list")

    assert await find_listed(engine, KEY) == [] and await count(engine) == 0


async def test_whether_any_list_is_loaded_is_known(engine, listed):
    assert await lists_loaded(engine) is True

    await replace_list_rows(engine, listed.version_id, [])

    assert await lists_loaded(engine) is False
