"""Running the cases of a split and reporting on them (PR 3.2.1, 3.2.3 and 3.2.4)."""

from uuid import uuid4

from golden_cases import case

from evals.dataset import split_of
from evals.report import METRICS, compare, markdown, summarize
from evals.runner import pick, run
from evals.schema import GoldenCase

GOLD = uuid4()


def golden(number: int, **changes) -> GoldenCase:
    return GoldenCase(**case(case_id=f"fees-{number:04d}", question=f"Q{number}?", **changes))


def row(case_id: str, found: bool, **changes) -> dict:
    scores = dict.fromkeys(METRICS, 1.0 if found else 0.0)
    return {"case_id": case_id, "category": "fees", "lang": "en"} | scores | changes


# Only verified cases count; drafts are measured only when asked for, to try the plumbing.
def test_cases_of_one_split_are_picked_and_drafts_only_on_request() -> None:
    cases = [golden(n) for n in range(1, 30)]
    verified = golden(100, status="verified", reviewer="owner", verified_at="2026-12-29")

    assert pick([*cases, verified], "dev", drafts=False) == (
        [verified] if split_of(verified.case_id) == "dev" else []
    )
    assert {split_of(c.case_id) for c in pick(cases, "test", drafts=True)} == {"test"}


async def test_each_case_is_searched_and_scored() -> None:
    asked = []

    async def search(question: str):
        asked.append(question)
        return [uuid4(), GOLD]

    rows = await run([golden(1)], {"fees-0001": {GOLD}}, search)

    assert asked == ["Q1?"]
    assert rows[0]["recall@5"] == 1.0 and rows[0]["mrr"] == 0.5 and rows[0]["hit@1"] == 0.0
    assert rows[0]["retrieved"][1] == str(GOLD)


# A case without a gold passage (no_answer, personal) has nothing to retrieve.
async def test_a_case_without_gold_chunks_is_left_out() -> None:
    async def search(question: str):
        return []

    assert await run([golden(1)], {}, search) == []


def test_results_are_summed_up_overall_and_by_slice() -> None:
    rows = [row("a", True), row("b", False, category="rules", lang="hi")]

    summary = summarize(rows)

    assert summary["all"]["cases"] == 2 and summary["all"]["recall@10"] == 0.5
    assert summary["category:rules"]["recall@10"] == 0.0
    assert summary["lang:en"]["recall@10"] == 1.0


def test_a_run_is_compared_with_the_baseline_case_by_case() -> None:
    before = {
        "summary": summarize([row("a", True), row("b", False)]),
        "found": {"a": True, "b": False},
    }
    rows = [row("a", False), row("b", True)]

    changes = compare(before, rows)

    assert changes["flipped_to_pass"] == ["b"] and changes["flipped_to_fail"] == ["a"]
    assert changes["delta"]["recall@10"] == 0.0


def test_the_report_names_the_index_and_shows_small_slices() -> None:
    text = markdown({"split": "dev", "index": "idx_x", "drafts": True}, summarize([row("a", True)]))

    assert "idx_x" in text and "unverified drafts" in text and "category:fees" in text
    assert "small" in text
