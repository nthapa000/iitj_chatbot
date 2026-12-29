"""Tests for the source allow-list, contacts and exclusions (PR 2.1.5)."""

import re
from pathlib import Path

import pytest
from sqlalchemy import text

from app.corpus.public import (
    load_contacts,
    load_exclusions,
    load_sources,
    upsert_sources,
)

DATA_DIR = Path(__file__).resolve().parents[3] / "data" / "sources"
CONTACTS = Path(__file__).resolve().parents[2] / "app" / "generation" / "contacts.yaml"
ALLOWED_HOSTS = ("iitj.ac.in", "nirfindia.org")


# Write a small YAML file in the temp folder and return its path.
def write_yaml(tmp_path: Path, name: str, content: str) -> Path:
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    return path


SOURCE_YAML = """
- source_id: academics
  base_url: https://iitj.ac.in/office-of-academics/en/
  office: academics
  crawl_plan: pages
  seeds: [academics]
  authority_default: 1
  enabled: true
"""


# ---- the committed files ----


# Every committed source is an https page on an allow-listed host, with seeds and a valid plan.
def test_committed_sources_are_https_allow_listed_and_have_seeds() -> None:
    sources = load_sources(DATA_DIR / "sources.yaml")

    assert sources
    assert len({source.source_id for source in sources}) == len(sources)
    for source in sources:
        host = source.base_url.split("/")[2]
        assert source.base_url.startswith("https://")
        assert host in ALLOWED_HOSTS or host.endswith(".iitj.ac.in")
        assert source.seeds


# Every committed contact is an iitj.ac.in office address (or null) with a source page.
def test_committed_contacts_are_office_addresses_with_a_source_url() -> None:
    offices = load_contacts(CONTACTS)

    assert offices
    for office in offices:
        assert office.source_url.startswith("https://iitj.ac.in/")
        for email in office.emails:
            assert email.address is None or email.address.endswith("@iitj.ac.in")


# The exclusion patterns catch tenders and recruitment but never the Gallery PDFs that hold rules.
def test_committed_exclusions_drop_tenders_but_keep_gallery_pdfs() -> None:
    exclusions = load_exclusions(DATA_DIR / "exclusions.yaml")
    url_patterns = [re.compile(item.pattern) for item in exclusions.url_patterns]
    tender = "https://iitj.ac.in/office-of-stores-purchase/en/tender-details"
    fee_pdf = "https://iitj.ac.in/PageImages/Gallery/07-2026/Fee-structure-for-AY-2026-27.pdf"

    assert any(pattern.search(tender) for pattern in url_patterns)
    assert not any(pattern.search(fee_pdf) for pattern in url_patterns)


# ---- checks on bad input ----


# A crawl plan outside notices, pages and full is refused.
def test_an_unknown_crawl_plan_is_refused(tmp_path) -> None:
    path = write_yaml(tmp_path, "s.yaml", SOURCE_YAML.replace("pages", "hourly"))

    with pytest.raises(ValueError, match="crawl_plan"):
        load_sources(path)


# A host outside the allow-list is refused.
def test_a_source_outside_the_allow_list_is_refused(tmp_path) -> None:
    path = write_yaml(tmp_path, "s.yaml", SOURCE_YAML.replace("iitj.ac.in", "example.com"))

    with pytest.raises(ValueError, match="allow-list"):
        load_sources(path)


# Authority is 1 to 4 (DESIGN 7.3).
def test_an_authority_outside_one_to_four_is_refused(tmp_path) -> None:
    path = write_yaml(
        tmp_path, "s.yaml", SOURCE_YAML.replace("authority_default: 1", "authority_default: 5")
    )

    with pytest.raises(ValueError, match="authority_default"):
        load_sources(path)


# Two sources with the same id are refused.
def test_a_duplicate_source_id_is_refused(tmp_path) -> None:
    path = write_yaml(tmp_path, "s.yaml", SOURCE_YAML + SOURCE_YAML)

    with pytest.raises(ValueError, match="duplicate"):
        load_sources(path)


# Broken YAML gives a message that names the file.
def test_invalid_yaml_names_the_file(tmp_path) -> None:
    path = write_yaml(tmp_path, "broken.yaml", "- source_id: [unclosed")

    with pytest.raises(ValueError, match="broken.yaml"):
        load_sources(path)


# A contact may have no email yet (null), but a non-iitj address is refused.
def test_contact_email_may_be_null_but_not_a_foreign_address(tmp_path) -> None:
    base = (
        "- office: registrar\n  name: Office of the Registrar\n  topics: [general]\n"
        "  source_url: https://iitj.ac.in/office-of-registrar/en/contact\n  verified: false\n"
        "  emails:\n    - label: general\n      address: {address}\n"
    )
    ok = write_yaml(tmp_path, "ok.yaml", base.format(address="null"))
    bad = write_yaml(tmp_path, "bad.yaml", base.format(address="someone@gmail.com"))

    assert load_contacts(ok)[0].emails[0].address is None
    with pytest.raises(ValueError, match="address"):
        load_contacts(bad)


# A pattern that is not a valid regular expression is refused with its text in the message.
def test_a_bad_regex_in_exclusions_is_refused(tmp_path) -> None:
    path = write_yaml(
        tmp_path,
        "e.yaml",
        "url_patterns:\n  - pattern: '(unclosed'\n    reason: test\nindex_url_patterns: []\n",
    )

    with pytest.raises(ValueError, match="unclosed"):
        load_exclusions(path)


# ---- the database ----


# Read every column of every source row, ordered, to compare before and after a load.
async def read_sources(engine) -> list[tuple]:
    async with engine.connect() as connection:
        result = await connection.execute(text("select * from sources order by source_id"))
        return [tuple(row) for row in result]


# Loading the same file twice changes nothing.
async def test_loading_the_sources_twice_changes_nothing(engine, tmp_path) -> None:
    sources = load_sources(write_yaml(tmp_path, "s.yaml", SOURCE_YAML))

    await upsert_sources(engine, sources)
    first = await read_sources(engine)
    await upsert_sources(engine, sources)

    assert len(first) == 1
    assert await read_sources(engine) == first


# A reload updates what the file says but keeps what the crawler learned (robots_ok, last_crawl_at).
async def test_reloading_keeps_crawler_state_and_applies_file_changes(engine, tmp_path) -> None:
    await upsert_sources(engine, load_sources(write_yaml(tmp_path, "s.yaml", SOURCE_YAML)))
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "update sources set robots_ok = true, last_crawl_at = now() "
                "where source_id = 'academics'"
            )
        )

    changed = SOURCE_YAML.replace("[academics]", "[academics, Fee-Structure]")
    await upsert_sources(engine, load_sources(write_yaml(tmp_path, "s2.yaml", changed)))

    async with engine.connect() as connection:
        row = (
            await connection.execute(text("select seeds, robots_ok, last_crawl_at from sources"))
        ).one()
    assert row.seeds == ["academics", "Fee-Structure"]
    assert row.robots_ok is True
    assert row.last_crawl_at is not None


# ---- fixes from the review of PR 7 ----


# A seed is a path under base_url: a full URL or a path that climbs out would leave the allow-list.
@pytest.mark.parametrize(
    "seed", ["https://example.com/x", "//example.com/x", "../secret", "a/../../b", "http:evil"]
)
def test_a_seed_that_leaves_the_source_is_refused(tmp_path, seed) -> None:
    path = write_yaml(tmp_path, "s.yaml", SOURCE_YAML.replace("[academics]", f"['{seed}']"))

    with pytest.raises(ValueError, match="seed"):
        load_sources(path)


# An empty sources file is almost certainly a mistake, and would disable every source.
def test_an_empty_sources_file_is_refused(tmp_path) -> None:
    path = write_yaml(tmp_path, "s.yaml", "[]\n")

    with pytest.raises(ValueError, match="no sources"):
        load_sources(path)


# A source removed from the file is disabled, so the crawler stops visiting it; the row stays.
async def test_a_source_removed_from_the_file_is_disabled_not_deleted(engine, tmp_path) -> None:
    second = SOURCE_YAML.replace("academics\n", "students\n").replace("[academics]", "[students]")
    both = load_sources(write_yaml(tmp_path, "both.yaml", SOURCE_YAML + second))
    only_first = load_sources(write_yaml(tmp_path, "one.yaml", SOURCE_YAML))

    await upsert_sources(engine, both)
    await upsert_sources(engine, only_first)

    async with engine.connect() as connection:
        rows = await connection.execute(text("select source_id, enabled from sources order by 1"))
        assert [tuple(row) for row in rows] == [("academics", True), ("students", False)]
