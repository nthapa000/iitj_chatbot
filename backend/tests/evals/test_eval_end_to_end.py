"""The whole harness on a small corpus with fake providers: this is what CI runs (PR 3.2.1)."""

from uuid import uuid4

from golden_cases import case
from sqlalchemy import text

from app.corpus.public import (
    Chunk,
    FetchedFile,
    RegisterEntry,
    SourceEntry,
    record_clean,
    record_fetch,
    replace_chunks,
    save_rule_register,
    upsert_sources,
)
from evals.runner import run
from evals.schema import GoldenCase
from evals.spans import resolve
from ingestion.indexing.handler import index_one
from scripts.eval import searcher

SOURCE = SourceEntry(
    source_id="academics",
    base_url="https://iitj.ac.in/academics/en/",
    office="academics",
    crawl_plan="pages",
    seeds=["fees"],
    authority_default=1,
)


async def test_a_case_is_resolved_searched_and_scored(engine) -> None:
    async with engine.begin() as connection:
        await connection.execute(text("truncate index_versions cascade"))
    await upsert_sources(engine, [SOURCE])
    # The case is asked by an MTech student, so the search looks their regulation up.
    rule = RegisterEntry(
        id="pg", title="PG rules", doc_type="regulation", sha256="a" * 64, programs=["MTech"],
        quotes=["For students"], source="https://iitj.ac.in/x",
    )  # fmt: skip
    await save_rule_register(engine, [rule])
    url = "https://iitj.ac.in/fees.pdf"
    file = FetchedFile(url, "fees", "fee", "f".ljust(64, "0"), "raw/fees", *[None] * 3)
    version_id = (await record_fetch(engine, SOURCE, file)).version_id
    await record_clean(engine, version_id, text_sha256="fees", skip_reason=None)
    passage = "Hostel fee Rs 3800 per semester."
    await replace_chunks(engine, version_id, [Chunk(uuid4(), "clause", passage, "Fees.", 2, [], 6)])
    await index_one(engine, version_id, "fake-embed")
    asked = GoldenCase(**case(gold_spans=[{"version_id": version_id, "quote": passage}]))
    found = await resolve(engine, [asked])

    for kind in ("dense", "sparse", "hybrid"):
        (row,) = await run([asked], found.gold, searcher(engine, kind, "fake-embed"))
        assert row["recall@5"] == 1.0 and row["mrr"] == 1.0
