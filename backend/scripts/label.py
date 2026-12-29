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
from evals.dataset import GOLDEN_DIR, check_cases, load_cases, save_cases
from evals.label import ask_case, ask_picks, ask_quote, interleave, review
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
async def show_passages(engine: AsyncEngine, question: str) -> list[tuple[str, str, str]]:
    settings = Settings()
    (vector,) = await embed([question])
    by_words = await search_sparse(engine, question, TOP)
    by_meaning = await search_dense(engine, vector, settings.embed_model, TOP)
    pairs = [[(hit.chunk_id, hit.version_id) for hit in hits] for hits in (by_words, by_meaning)]
    picked = interleave(*pairs, TOP)
    previews = await get_previews(engine, [chunk_id for chunk_id, _ in picked])
    found = []
    for number, (chunk_id, version_id) in enumerate(picked, start=1):
        _, title, passage = previews[chunk_id]
        print(f"\n{number}. {title}\n{passage}")
        found.append((str(chunk_id), version_id, passage))
    return found


# Ask for the rest of a case and save it, unless the set would then be wrong.
def keep_case(question: str, spans: list[GoldSpan], ask, source: str = "synthetic") -> None:
    cases, problems = load_cases(GOLDEN_DIR)
    if problems:
        sys.exit("\n".join(problems))
    case = ask_case(question, spans, cases, ask, today())
    case = case.model_copy(update={"source": source})
    problems = check_cases([*cases, case])
    if problems:
        print("\n".join(["not saved:", *problems]))
        return
    same = [c for c in cases if c.category == case.category]
    save_cases(GOLDEN_DIR, case.category, [*same, case])
    print(f"saved {case.case_id}")


# A new case from the passages picked for a question; the person doing this has checked it.
async def add_case(engine: AsyncEngine, question: str) -> None:
    # A line that cannot be read would be lost on saving, so nothing is added until it is fixed.
    _, problems = load_cases(GOLDEN_DIR)
    if problems:
        sys.exit("\n".join(problems))
    found = await show_passages(engine, question)
    spans = []
    for number in ask_picks(len(found), input):
        _, version_id, passage = found[number - 1]
        spans.append(GoldSpan(version_id=version_id, quote=ask_quote(passage, input)))
    keep_case(question, spans, input)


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
