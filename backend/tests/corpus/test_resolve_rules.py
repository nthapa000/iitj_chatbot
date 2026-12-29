"""Tests for the rules of a cohort: the register names them, the index holds their documents."""

from datetime import date

import pytest
from sqlalchemy import text

from app.corpus.public import (
    FetchedFile,
    Labels,
    RegisterEntry,
    SourceEntry,
    record_clean,
    record_fetch,
    resolve_rules,
    save_rule_register,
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
SOON = date(2027, 1, 4)


# The file hash of a text in these tests.
def sha256_of(content: str) -> str:
    return content.encode().hex().ljust(64, "0")


def entry(rule_id: str, **fields) -> RegisterEntry:
    given = {"doc_type": "regulation", "sha256": sha256_of(rule_id)} | fields
    source = "https://iitj.ac.in/x"
    return RegisterEntry(
        id=rule_id, title=f"Title of {rule_id}", quotes=["For students"], source=source, **given
    )


REGISTER = [
    entry("old", programs=["BTech", "MTech"], enrolled_from=201907),
    entry("new", programs=["MTech"], enrolled_from=202207),
    entry("now", doc_type="amendment", effective_from=TODAY),
    entry("soon", doc_type="amendment", effective_from=SOON),
    entry("page", doc_type="amendment", sha256=None, page="iitj.ac.in/branch", programs=["BTech"]),
    entry("fees", doc_type="calendar"),
]


# Store a file that is ready for the index. The same `content` at another address is a copy.
@pytest.fixture
async def save(engine):
    await upsert_sources(engine, [SOURCE])
    await save_rule_register(engine, REGISTER)

    async def _save(name: str, content: str, reason: str | None = None) -> str:
        sha256 = sha256_of(content)
        url = f"https://iitj.ac.in/{name}"
        file = FetchedFile(url, name, "notice", sha256, f"raw/{sha256}.pdf", *[None] * 3)
        version_id = (await record_fetch(engine, SOURCE, file)).version_id
        await record_clean(engine, version_id, text_sha256=content, skip_reason=reason)
        return version_id

    return _save


async def retire(engine, version_id: str) -> None:
    async with engine.begin() as connection:
        query = "update document_versions set status = 'retired' where version_id = :id"
        await connection.execute(text(query), {"id": version_id})


async def test_a_rule_points_to_its_one_indexed_document(engine, save):
    await save("a-copy-with-a-longer-name.pdf", "old")
    old = await save("a.pdf", "old")
    page = await save("Branch", "any text of the page")
    found = await resolve_rules(engine, "BTech", 202107, TODAY)
    assert (found.base.rule_id, found.base.version_id) == ("old", old)
    assert found.base.title == "Title of old"
    assert {rule.rule_id: rule.version_id for rule in found.amendments} == {
        "now": None,
        "page": page,
    }
    assert [(rule.rule_id, rule.effective_from) for rule in found.upcoming] == [("soon", SOON)]


async def test_a_programme_without_a_regulation_has_no_base(engine, save):
    assert (await resolve_rules(engine, "MBA", 202507, TODAY)).base is None


# The rules of an older batch would be a wrong answer that looks right.
@pytest.mark.parametrize("problem", ["missing", "in review", "retired"])
async def test_a_missing_document_never_brings_back_an_older_regulation(engine, save, problem):
    await save("a.pdf", "old")
    if problem != "missing":
        new = await save("b.pdf", "new", "needs_review" if problem == "in review" else None)
        if problem == "retired":
            await retire(engine, new)
    base = (await resolve_rules(engine, "MTech", 202507, TODAY)).base
    assert (base.rule_id, base.version_id) == ("new", None)


async def test_the_next_copy_takes_the_place_of_a_retired_one(engine, save):
    await retire(engine, await save("b.pdf", "old"))
    copy = await save("b-second-address.pdf", "old")
    assert (await resolve_rules(engine, "BTech", 202107, TODAY)).base.version_id == copy


async def test_loading_the_register_again_replaces_it(engine, save):
    await save_rule_register(engine, REGISTER[:1])
    await save_rule_register(engine, REGISTER[:1])
    found = await resolve_rules(engine, "MTech", 202507, TODAY)
    assert (found.base.rule_id, found.amendments, found.upcoming) == ("old", [], [])


# "We have no regulation for you" must not be the answer when nobody loaded the register.
async def test_an_empty_register_is_an_error(engine):
    async with engine.begin() as connection:
        await connection.execute(text("delete from rules"))
    with pytest.raises(LookupError, match="make sources"):
        await resolve_rules(engine, "MTech", 202507, TODAY)


async def test_the_labels_of_an_old_version_do_not_describe_the_document(engine, save):
    first = Labels(title="old", doc_type="notice", authority=2, published=date(2024, 1, 1))
    second = Labels(title="new", doc_type="fee", authority=1, published=date(2025, 1, 1))
    versions = [await save("a.pdf", "first"), await save("a.pdf", "second")]
    for version_id, content, labels in [
        (versions[1], "second", second),
        (versions[0], "first", first),
    ]:
        await record_clean(engine, version_id, text_sha256=content, skip_reason=None, labels=labels)
    query = """
        select d.title, d.doc_type, v.status, v.published::text
        from document_versions v join documents d using (doc_id) order by v.published
    """
    async with engine.connect() as connection:
        rows = [tuple(row) for row in await connection.execute(text(query))]
    expected = [("new", "fee", "superseded", "2024-01-01"), ("new", "fee", "current", "2025-01-01")]
    assert rows == expected
