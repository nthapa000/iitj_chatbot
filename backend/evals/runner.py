"""Run the golden cases of a split through a search and score each one (PR 3.2.1)."""

from collections.abc import Awaitable, Callable
from uuid import UUID

from evals.dataset import split_of
from evals.metrics import hit_at, ndcg_at, recall_at, reciprocal_rank
from evals.schema import Cohort, GoldenCase

# A search takes a question and who asks it, and returns chunk ids, best first. It never sees the
# rest of the case, which holds the answer.
Search = Callable[[str, Cohort | None], Awaitable[list[UUID]]]


# The cases of one split. Drafts are only for trying the plumbing: their numbers count nothing.
def pick(cases: list[GoldenCase], split: str, drafts: bool) -> list[GoldenCase]:
    return [
        case
        for case in cases
        if split_of(case.case_id) == split and (drafts or case.status == "verified")
    ]


# The scores of one ranked list.
def score(gold: list[set[UUID]], ranked: list[UUID]) -> dict[str, float]:
    return {
        "recall@5": recall_at(gold, ranked, 5),
        "recall@10": recall_at(gold, ranked, 10),
        "recall@30": recall_at(gold, ranked, 30),
        "hit@1": hit_at(gold, ranked, 1),
        "mrr": reciprocal_rank(gold, ranked),
        "ndcg@10": ndcg_at(gold, ranked, 10),
    }


# One row per case that needs a passage, with what was returned. A follow-up is left out: searched
# as typed it would always miss, and joining it to its turns is the rewrite's job (D-085).
async def run(
    cases: list[GoldenCase], gold: dict[str, list[set[UUID]]], search: Search
) -> list[dict]:
    rows = []
    for case in cases:
        if case.case_id not in gold or case.turns:
            continue
        ranked = await search(case.question, case.cohort)
        facts = {"case_id": case.case_id, "category": case.category, "lang": case.lang}
        found = {"retrieved": [str(chunk_id) for chunk_id in ranked]}
        rows.append(facts | score(gold[case.case_id], ranked) | found)
    return rows
