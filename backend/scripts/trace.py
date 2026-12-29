"""Show how one question is searched for one student: both lists and the joined one (C9).

make trace q="attendance rule" cohort=MTech,regular,202507
"""

import argparse
import asyncio
import sys
import time
from typing import get_args

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.config import Settings
from app.corpus.public import Mode, Program, RuleSet, get_previews
from app.retrieval.public import Cohort, Hit, Reranked, live_build, rerank, search

SHOWN = 10
SNIPPET_CHARS = 90


# "MTech,regular,202507"; a part may be left empty. A typo must not pass as "unknown".
def parse_cohort(typed: str) -> Cohort | None:
    if not typed.strip():
        return None
    program, mode, joined = ([part.strip() or None for part in typed.split(",")] + [None] * 2)[:3]
    if program and program not in get_args(Program):
        raise ValueError(f"program is one of {', '.join(get_args(Program))}, not {program}")
    if mode and mode not in get_args(Mode):
        raise ValueError(f"mode is one of {', '.join(get_args(Mode))}, not {mode}")
    if joined and not (len(joined) == 6 and joined.isdigit()):
        raise ValueError(f"joined is the joining month as YYYYMM, not {joined}")
    return Cohort(program, mode, int(joined) if joined else None)


# Which rules this student follows, and which of them the index cannot quote.
def show_rules(rules: RuleSet | None) -> None:
    if rules is None:
        print("rules: not looked up (programme or joining month unknown)")
        return
    for rule in [rules.base, *rules.amendments, *rules.upcoming]:
        if rule:
            later = f", from {rule.effective_from}" if rule in rules.upcoming else ""
            missing = "" if rule.version_id else ", NOT in the index"
            print(f"rules: {rule.rule_id}{later}{missing}")
    if rules.base is None:
        print("rules: no regulation for this programme")


# One ranked list with the document and the start of each passage.
async def show(engine: AsyncEngine, name: str, hits: list[Hit]) -> None:
    previews = await get_previews(engine, [hit.chunk_id for hit in hits[:SHOWN]])
    print(f"\n{name}: {len(hits)} passages")
    for rank, hit in enumerate(hits[:SHOWN], start=1):
        _, title, passage = previews[hit.chunk_id]
        snippet = " ".join(passage.split())[:SNIPPET_CHARS]
        print(f"  {rank:2}. {hit.score:7.4f}  {hit.doc_type:11} {title}\n      {snippet}")


# What the answer would read: the reranker's choice, or nothing.
def show_chosen(chosen: Reranked) -> None:
    how = " (reranker unavailable: fused order)" if chosen.degraded else ""
    print(f"\nfor the answer: {len(chosen.passages)} passages{how}")
    if not chosen.passages:
        print("  NOT_FOUND")
    for rank, item in enumerate(chosen.passages, start=1):
        score = "     -" if item.score is None else f"{item.score:6.3f}"
        snippet = " ".join(item.text.split())[:SNIPPET_CHARS]
        print(f"  {rank:2}. {score}  {item.hit.doc_type:11} {item.doc_id}\n      {snippet}")


async def main(question: str, cohort: Cohort | None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    settings = Settings()
    engine = create_async_engine(settings.database_url.get_secret_value())
    try:
        started = time.monotonic()
        found = await search(engine, question, cohort, settings.embed_model)
        took = (time.monotonic() - started) * 1000
        print(f"question: {question}\nstudent: {cohort or 'unknown'}")
        print(f"index: {await live_build(engine)}, embeddings: {settings.embed_provider}")
        print(f"searched in {took:.0f} ms" + (", keywords only" if found.degraded else ""))
        show_rules(found.rules)
        await show(engine, "by meaning", found.dense)
        await show(engine, "by keywords", found.sparse)
        await show(engine, "joined", found.hits)
        show_chosen(await rerank(engine, question, found.hits, settings))
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question")
    parser.add_argument("--cohort", type=parse_cohort, default=None)
    arguments = parser.parse_args()
    asyncio.run(main(arguments.question, arguments.cohort), loop_factory=asyncio.SelectorEventLoop)
