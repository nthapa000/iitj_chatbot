"""Check golden drafts, or add a case from a search.

make label                      go through every draft
make label c=fees               only one category
make label q="hostel fee"       search, pick the passage that answers, save a new case
"""

import argparse
import asyncio
import sys

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.config import Settings
from app.corpus.public import get_parsed_version, get_previews
from app.llm_gateway.public import embed
from app.retrieval.public import search_dense, search_sparse
from app.shared.public import today
from evals.dataset import GOLDEN_DIR, load_cases, save_cases
from evals.label import new_case_id, propose_must_contain, review
from evals.schema import GoldenCase, GoldSpan

TOP = 10


# Where each gold passage comes from, to compare it with the real document.
async def addresses(engine: AsyncEngine, cases: list[GoldenCase]) -> dict[str, str]:
    found = {}
    for version_id in {span.version_id for case in cases for span in case.gold_spans}:
        version = await get_parsed_version(engine, version_id)
        found[version_id] = version.source_url if version else "not in this database"
    return found


def describe(case: GoldenCase, urls: dict[str, str]) -> None:
    cohort = case.cohort.model_dump(mode="json") if case.cohort else "not said"
    print(f"\n{'-' * 70}\n{case.case_id}  [{case.type}, {case.lang}]  cohort: {cohort}")
    print(f"Q: {case.question}\nexpected: {case.expected_status}", case.office or "")
    print(f"must contain: {case.must_contain}  must not: {case.must_not_contain}")
    for span in case.gold_spans:
        print(f"  from {urls.get(span.version_id)}  page {span.page}\n  > {span.quote}")


async def check_drafts(engine: AsyncEngine, category: str | None) -> None:
    cases, problems = load_cases(GOLDEN_DIR)
    if problems:
        sys.exit("\n".join(problems))
    urls = await addresses(engine, cases)
    for name in sorted({case.category for case in cases}):
        if category in (None, name):
            review(
                [case for case in cases if case.category == name],
                input,
                lambda case: describe(case, urls),
                lambda left, name=name: save_cases(GOLDEN_DIR, name, left),
                today(),
            )


# The passages that might answer the question, numbered for picking.
async def show_passages(engine: AsyncEngine, question: str) -> list[tuple[str, str]]:
    settings = Settings()
    (vector,) = await embed([question])
    hits = await search_sparse(engine, question, TOP)
    hits += await search_dense(engine, vector, settings.embed_model, TOP)
    unique = list({hit.chunk_id: hit for hit in hits}.values())[:TOP]
    previews = await get_previews(engine, [hit.chunk_id for hit in unique])
    found = []
    for number, hit in enumerate(unique, start=1):
        _, title, passage = previews[hit.chunk_id]
        print(f"\n{number}. {title}\n{passage}")
        found.append((hit.version_id, passage))
    return found


# A new case from the passages picked for a question; the person doing this has checked it.
async def add_case(engine: AsyncEngine, question: str) -> None:
    found = await show_passages(engine, question)
    picked = [found[int(number) - 1] for number in input("\nwhich answer it? (1,3): ").split(",")]
    spans = []
    for version_id, passage in picked:
        quote = input("quote (copy the sentence; empty = whole passage): ").strip() or passage
        spans.append(GoldSpan(version_id=version_id, quote=quote))
    proposed = propose_must_contain(" ".join(span.quote for span in spans))
    typed = input(f"must contain (comma separated, empty = {proposed}): ")
    category, kind = input("category, type: ").replace(" ", "").split(",")
    cohort = input("program, mode, joined YYYYMM (empty = not said): ").replace(" ", "")
    cases, _ = load_cases(GOLDEN_DIR)
    case = GoldenCase(
        case_id=new_case_id(category.replace("_", "-"), cases),
        question=question,
        lang=input("language (en, hi, hinglish): "),
        cohort=dict(zip(("program", "mode", "joined"), cohort.split(","), strict=True))
        if cohort
        else None,
        category=category,
        type=kind,
        expected_status="answered",
        must_contain=[fact.strip() for fact in typed.split(",") if fact.strip()] or proposed,
        gold_spans=spans,
        status="verified",
        reviewer="owner",
        verified_at=today(),
    )
    save_cases(GOLDEN_DIR, category, [c for c in cases if c.category == category] + [case])
    print(f"saved {case.case_id}")


async def main(question: str | None, category: str | None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    engine = create_async_engine(Settings().database_url.get_secret_value())
    try:
        if question:
            await add_case(engine, question)
        else:
            await check_drafts(engine, category)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--q")
    parser.add_argument("--category")
    arguments = parser.parse_args()
    asyncio.run(main(arguments.q, arguments.category), loop_factory=asyncio.SelectorEventLoop)
