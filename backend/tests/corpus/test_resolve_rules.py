"""Tests for the rules of a cohort as they are read from the stored versions."""

from datetime import date

import pytest
from sqlalchemy import text

from app.corpus.public import (
    FetchedFile,
    Labels,
    SourceEntry,
    record_clean,
    record_fetch,
    resolve_rules,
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
TODAY = date(2026, 12, 29)
OLD = {"programs": ["BTech", "MTech"], "enrolled_from": 201907}
NEW = {"programs": ["MTech"], "enrolled_from": 202207}


# Store a file with its labels. The same `content` at another address is a copy.
@pytest.fixture
async def save(engine):
    await upsert_sources(engine, [SOURCE])

    async def _save(name: str, content: str, reason: str | None = None, **labels) -> str:
        sha256 = content.encode().hex().ljust(64, "0")
        url = f"https://iitj.ac.in/{name}.pdf"
        file = FetchedFile(url, name, "notice", sha256, f"raw/{sha256}.pdf", *[None] * 3)
        version_id = (await record_fetch(engine, SOURCE, file)).version_id
        described = Labels(title=name, authority=1, **{"doc_type": "regulation"} | labels)
        await record_clean(
            engine, version_id, text_sha256=content, skip_reason=reason, labels=described
        )
        return version_id

    return _save


async def test_only_the_indexed_copy_of_a_rule_is_returned(engine, save):
    await save("a-copy-with-a-longer-name", "old", applies_to=OLD)
    old = await save("a", "old", applies_to=OLD)
    new = await save("b", "new", applies_to=NEW)
    assert (await resolve_rules(engine, "MTech", 202107, TODAY)).base.version_id == old
    assert (await resolve_rules(engine, "MTech", 202507, TODAY)).base.version_id == new
    assert (await resolve_rules(engine, "MBA", 202507, TODAY)).base is None


async def test_amendments_keep_their_dates_and_other_documents_are_no_rules(engine, save):
    now = await save("a", "now", doc_type="amendment", effective_from=TODAY, applies_to=OLD)
    later = date(2027, 1, 4)
    soon = await save("b", "soon", doc_type="amendment", effective_from=later, applies_to=OLD)
    await save("c", "fees", doc_type="fee", applies_to=OLD)
    found = await resolve_rules(engine, "BTech", 202107, TODAY)
    assert found.base is None
    assert [rule.version_id for rule in found.amendments] == [now]
    assert [(rule.version_id, rule.effective_from) for rule in found.upcoming] == [(soon, later)]


async def test_a_rule_that_waits_for_review_or_is_retired_is_not_served(engine, save):
    await save("a", "review", reason="needs_review", applies_to=OLD)
    retired = await save("b", "old", applies_to=OLD)
    copy = await save("b-second-address", "old", applies_to=OLD)
    async with engine.begin() as connection:
        query = "update document_versions set status = 'retired' where version_id = :id"
        await connection.execute(text(query), {"id": retired})
    assert (await resolve_rules(engine, "BTech", 202107, TODAY)).base.version_id == copy


async def test_the_labels_of_an_old_version_do_not_describe_the_document(engine, save):
    old = await save("a", "first", published=date(2024, 1, 1), doc_type="notice")
    await save("a", "second", published=date(2025, 1, 1), doc_type="fee")
    again = {"title": "old title", "doc_type": "notice", "authority": 2}
    await record_clean(
        engine,
        old,
        text_sha256="first",
        skip_reason=None,
        labels=Labels(**again, published=date(2024, 2, 2)),
    )
    query = """
        select d.title, d.doc_type, v.status, v.published::text
        from document_versions v join documents d using (doc_id) order by v.published
    """
    async with engine.connect() as connection:
        rows = [tuple(row) for row in await connection.execute(text(query))]
    assert rows == [("a", "fee", "superseded", "2024-02-02"), ("a", "fee", "current", "2025-01-01")]
