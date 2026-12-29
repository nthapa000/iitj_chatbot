"""Finding the chunks a gold quote points at (EVALS sections 4.3 and 4.4, PR 3.1.4)."""

from uuid import uuid4

import pytest
from golden_cases import case
from sqlalchemy import text

from app.corpus.public import (
    Chunk,
    FetchedFile,
    SourceEntry,
    record_clean,
    record_fetch,
    replace_chunks,
    upsert_sources,
)
from evals.schema import GoldenCase
from evals.spans import resolve

SOURCE = SourceEntry(
    source_id="academics",
    base_url="https://iitj.ac.in/academics/en/",
    office="academics",
    crawl_plan="pages",
    seeds=["fees"],
    authority_default=1,
)
PASSAGE = "Fees of 2026-27:\nHostel fee   Rs 3800 per semester."


@pytest.fixture
async def stored(engine):
    await upsert_sources(engine, [SOURCE])

    async def _add(name: str, said: str = "fee text") -> tuple[str, Chunk]:
        url = f"https://iitj.ac.in/{name}.pdf"
        file = FetchedFile(url, name, "fee", name.ljust(64, "0"), f"raw/{name}", *[None] * 3)
        version_id = (await record_fetch(engine, SOURCE, file)).version_id
        await record_clean(engine, version_id, text_sha256=said, skip_reason=None)
        chunk = Chunk(uuid4(), "clause", PASSAGE, "Fees.", 2, ["Fees"], 9)
        await replace_chunks(engine, version_id, [chunk])
        return version_id, chunk

    return _add


def asking(version_id: str, quote: str = "Hostel fee Rs 3800", **changes) -> GoldenCase:
    return GoldenCase(**case(gold_spans=[{"version_id": version_id, "quote": quote}], **changes))


# Chunk ids change with every re-chunking; the quote finds them again, whatever the spaces.
async def test_a_quote_resolves_to_the_chunks_that_hold_it(engine, stored) -> None:
    version_id, chunk = await stored("fees")

    found = await resolve(engine, [asking(version_id)])

    assert found.gold == {"fees-0001": [{chunk.chunk_id}]}
    assert found.unresolved == [] and found.expired == set()


async def test_a_quote_nothing_holds_is_reported(engine, stored) -> None:
    version_id, _ = await stored("fees")
    cases = [asking(version_id, "Hostel fee Rs 9999"), asking("doc_none-1", case_id="fees-0002")]

    found = await resolve(engine, cases)

    reasons = {case_id: why for case_id, _, why in found.unresolved}
    assert reasons == {"fees-0001": "no chunk holds the quote", "fees-0002": "no such version"}
    # The case stays in the run as a passage nothing can find.
    assert found.gold == {"fees-0001": [set()], "fees-0002": [set()]}


# Search only has one copy of a text, so a case must point at that copy.
async def test_a_quote_from_a_copy_that_is_not_searched_is_reported(engine, stored) -> None:
    await stored("fees")
    copy, _ = await stored("fees-again-under-a-longer-address")

    found = await resolve(engine, [asking(copy)])

    assert [why for _, _, why in found.unresolved] == ["this version is not searched"]


async def test_a_case_expires_with_its_document(engine, stored) -> None:
    version_id, _ = await stored("fees")
    async with engine.begin() as connection:
        await connection.execute(text("update document_versions set status = 'superseded'"))

    found = await resolve(engine, [asking(version_id)])

    assert found.expired == {"fees-0001"} and found.unresolved == []
