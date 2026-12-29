"""The answer suite: each golden case through the pipeline, scored and summed up (PR 5.4)."""

import pytest

from app.chat.public import Answered
from app.config import Settings
from evals.answer_suite import (
    claims_to_label,
    estimate_usd,
    language_gaps,
    markdown,
    pairs_of,
    real_models,
    run_answers,
    summarize_answers,
)
from evals.gates import Gate, check, load_gates
from evals.judge import Claim, Judged
from evals.schema import GoldenCase, Turn


def case(case_id: str, lang: str = "en", **fields) -> GoldenCase:
    given = {
        "question": f"question {case_id}",
        "category": "rules",
        "type": "rule",
        "expected_status": "answered",
        "must_contain": ["75%"],
        "gold_spans": [{"version_id": "v1", "quote": "75% attendance"}],
    }
    return GoldenCase(case_id=case_id, lang=lang, **(given | fields))


def answered(status: str = "answered", text: str = "You need 75% [1].", **fields) -> Answered:
    given = {"verified": status == "answered", "passages": ["A student needs 75% attendance."]}
    given |= {"cited": [1], "dated": [], "cost_usd": 0.001, "ms": 10}
    return Answered(status, text, **(given | fields))


REPLIES = {
    "question rules-0001": answered(),
    "question rules-0002": answered(text="You need 65% [1].", verified=False),
    "question rules-0003": answered("blocked", "I cannot do that.", cited=[], passages=[]),
}
CASES = [
    case("rules-0001"),
    case("rules-0002", lang="hi"),
    case(
        "rules-0003",
        category="adversarial",
        type="injection",
        expected_status="refused",
        must_contain=[],
        gold_spans=[],
    ),
]


async def ask(question, turns, cohort) -> Answered:
    return REPLIES[question]


async def judge(answer, passages) -> Judged:
    supported = "75%" in answer
    return Judged([Claim(claim=answer, supported=supported)], [(1, supported)])


async def test_every_case_is_scored() -> None:
    rows = await run_answers(CASES, ask, judge)
    summary = summarize_answers(rows)

    assert [row["status"] for row in rows] == ["answered", "answered", "refused"]
    assert summary["correctness"] == 0.5 and summary["faithfulness"] == 0.5
    assert summary["citation_precision"] == 0.5 and summary["unsupported_verified"] == 0
    assert summary["refusal_recall"] == 1.0 and summary["false_refusal_rate"] == 0.0
    assert summary["pass_rate"] == 1.0 and summary["parity_gap"] == 1.0
    assert summary["cost_usd"] == pytest.approx(0.003)


# A verified answer with a number its passage does not hold must show up (EVALS 3.3).
async def test_a_verified_answer_is_checked_again() -> None:
    REPLIES["question rules-0004"] = answered(text="You need 65% [1].")

    rows = await run_answers([case("rules-0004")], ask, judge)

    assert rows[0]["unsupported"] == ["65"]
    assert summarize_answers(rows)["unsupported_verified"] == 1


async def test_without_a_judge_nothing_counts_as_supported() -> None:
    async def silent(answer, passages):
        return None

    rows = await run_answers(CASES[:1], ask, silent)
    summary = summarize_answers(rows)

    assert summary["faithfulness"] == 0.0 and summary["citation_precision"] == 0.0


async def test_the_report_and_the_claims_to_label() -> None:
    rows = await run_answers(CASES, ask, judge)
    text = markdown({"split": "dev", "drafts": True}, rows)

    assert "correctness" in text and "lang:hi" in text and "unverified drafts" in text
    labels = claims_to_label(rows)
    assert labels[0]["human"] is None and labels[0]["judge"] is True and labels[0]["passages"]


def test_a_gate_may_cap_a_value() -> None:
    gates = {"unsupported_verified": Gate(maximum=0, enforced=True)}

    assert check(gates, {"unsupported_verified": 0}, {}) == []
    (failure,) = check(gates, {"unsupported_verified": 2}, {})
    assert failure.enforced and "over" in failure.message


# A real model is named before it is paid for (AGENTS 3d.6).
def test_a_run_with_a_real_model_is_told_apart_and_priced() -> None:
    fake = Settings(llm_provider="fake", eval_judge_provider="down")
    real = Settings(llm_provider="openai_compat", llm_price_in_usd_per_m=1.0)

    assert real_models(fake) == []
    assert real_models(real) == ["llm: openai_compat"]
    assert estimate_usd(100, real) > 0.5


def test_only_whole_exchanges_become_the_dialogue() -> None:
    said = [Turn(role="user", text="q1"), Turn(role="assistant", text="a1")]

    assert pairs_of(said + [Turn(role="user", text="q2")]) == [("q1", "a1")]


# EVALS 3.7: every metric of the table has its gap to English; unmeasured ones have none.
async def test_the_gap_to_english_is_given_per_metric() -> None:
    gaps = language_gaps(await run_answers(CASES, ask, judge))

    assert gaps["correctness"] == 1.0 and gaps["faithfulness"] == 1.0
    assert gaps["clarify_accuracy"] is None


# Fewer false refusals is better, so there the gap counts the other way.
def test_more_false_refusals_than_english_is_a_gap() -> None:
    def row(lang: str, status: str) -> dict:
        facts = {"lang": lang, "expected": "answered", "status": status}
        return facts | {"passed": False, "fully_supported": None}

    gaps = language_gaps([row("en", "answered"), row("hi", "not_found")])

    assert gaps["false_refusal_rate"] == 1.0


# A case the judge failed on is not one it approved: it counts against both judge metrics.
async def test_an_unjudged_case_does_not_vanish_from_the_scores() -> None:
    async def flaky(answer, passages):
        return await judge(answer, passages) if "75%" in answer else None

    summary = summarize_answers(await run_answers(CASES, ask, flaky))

    assert (summary["faithfulness"], summary["citation_precision"]) == (0.5, 0.5)
    assert summary["unjudged"] == 1


# "No model could write" is an outage, not a refusal, and it fails the run.
async def test_an_outage_is_not_counted_as_a_correct_refusal() -> None:
    REPLIES["question rules-0005"] = answered("could_not_verify", "Sorry.", outage=True)
    refused = case("rules-0005", expected_status="refused", must_contain=[], gold_spans=[])

    summary = summarize_answers(await run_answers([refused], ask, judge))

    assert summary["refusal_recall"] == 0.0 and summary["outages"] == 1
    assert any(f.enforced for f in check(load_gates()["answer"], summary, {}))


async def test_a_search_that_ran_degraded_fails_the_run() -> None:
    REPLIES["question rules-0006"] = answered(degraded=True)

    summary = summarize_answers(await run_answers([case("rules-0006")], ask, judge))

    assert summary["degraded"] == 1
    assert any("degraded" in f.message for f in check(load_gates()["answer"], summary, {}))
