"""Running the cases of a split and reporting on them (PR 3.2.1, 3.2.3 and 3.2.4)."""

from uuid import uuid4

import pytest
from golden_cases import case

from evals.dataset import split_of
from evals.report import METRICS, against, markdown, refusal, scores, summarize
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

    async def search(question: str, student):
        asked.append((question, student and student.program))
        return [uuid4(), GOLD]

    student = {"program": "MTech", "joined": 202507}
    rows = await run([golden(1, cohort=student)], {"fees-0001": [{GOLD}]}, search)

    assert asked == [("Q1?", "MTech")]
    assert rows[0]["recall@5"] == 1.0 and rows[0]["mrr"] == 0.5 and rows[0]["hit@1"] == 0.0
    assert rows[0]["retrieved"][1] == str(GOLD)


# A case without a gold passage (no_answer, personal) has nothing to retrieve.
async def test_a_case_without_gold_chunks_is_left_out() -> None:
    async def search(question: str, student):
        return []

    assert await run([golden(1)], {}, search) == []


def test_results_are_summed_up_overall_and_by_slice() -> None:
    rows = [row("a", True), row("b", False, category="rules", lang="hi")]

    summary = summarize(rows)

    assert summary["all"]["cases"] == 2 and summary["all"]["recall@10"] == 0.5
    assert summary["category:rules"]["recall@10"] == 0.0
    assert summary["lang:en"]["recall@10"] == 1.0


FACTS = {
    "index": "idx_1",
    "search": "dense",
    "embedding": "openai_compat: bge-m3",
    "drafts": False,
    "filters": True,
    "unresolved": 0,
}


def saved(rows: list[dict], **changes) -> dict:
    return FACTS | {"scores": scores(rows)} | changes


def test_a_run_is_compared_with_the_baseline_case_by_case() -> None:
    before = saved([row("a", True), row("b", False)])

    changes = against(before, FACTS, [row("a", False), row("b", True)])

    assert changes["flipped_to_pass"] == ["b"] and changes["flipped_to_fail"] == ["a"]
    assert changes["delta"]["recall@10"] == 0.0 and "warning" not in changes


# Adding hard cases must not look like a regression, nor losing them like a gain.
def test_the_change_is_measured_on_the_cases_both_runs_have() -> None:
    before = saved([row("a", True), row("gone", False)])

    changes = against(before, FACTS, [row("a", True), row("new", False)])

    assert changes["delta"]["recall@10"] == 0.0
    assert changes["added"] == ["new"] and changes["removed"] == ["gone"]


@pytest.mark.parametrize("key", ["embedding", "drafts"])
def test_runs_that_cannot_be_compared_give_no_change(key: str) -> None:
    before = saved([row("a", True)], **{key: "something else"})

    changes = against(before, FACTS, [row("a", False)])

    assert "delta" not in changes and key in changes["refused"]


def test_no_shared_case_gives_no_change_and_another_index_is_pointed_out() -> None:
    assert "delta" not in against(saved([row("a", True)]), FACTS, [row("b", True)])

    changes = against(saved([row("a", True)], index="idx_0"), FACTS, [row("a", True)])

    assert "idx_0" in changes["warning"] and changes["delta"]["recall@10"] == 0.0


# A baseline is what later runs are judged by, so a meaningless run must not replace it.
def test_only_a_real_and_complete_run_can_become_the_baseline() -> None:
    assert refusal(FACTS) is None
    assert "verified" in refusal(FACTS | {"drafts": True})
    assert "fake" in refusal(FACTS | {"embedding": "fake: fake-embed"})
    assert "unresolved" in refusal(FACTS | {"unresolved": 2})
    assert "filters" in refusal(FACTS | {"filters": False})
    keyword = {"search": "sparse", "embedding": "none (keyword search)"}
    assert refusal(FACTS | keyword) is None


def test_the_report_names_the_index_and_shows_small_slices() -> None:
    text = markdown({"split": "dev", "index": "idx_x", "drafts": True}, summarize([row("a", True)]))

    assert "idx_x" in text and "unverified drafts" in text and "category:fees" in text
    assert "small" in text


# A follow-up means nothing without its earlier turns, which only the rewrite can join to it.
async def test_a_follow_up_is_not_scored_by_the_search_alone() -> None:
    async def search(question: str, student):
        return [GOLD]

    turns = [{"role": "user", "text": "Q?"}, {"role": "assistant", "text": "A."}]
    follow_up = golden(1, type="multi_turn", turns=turns)

    assert await run([follow_up], {"fees-0001": [{GOLD}]}, search) == []
