"""The judge splits an answer into claims and checks each against the passages (EVALS 3.2, 3.4)."""

import json

import pytest

from app.llm_gateway import gateway
from app.llm_gateway.providers import FakeProvider
from evals.judge import judge_answer, sentences_cited

PASSAGES = [
    "You need at least 75% attendance in each course. Below that you get an X grade.",
    "An appeal goes to the Dean.",
]
ANSWER = "You need 75% attendance [1]. You may appeal to the Dean within 7 days [2]."


def claim(text: str, supported: bool, evidence: str = "") -> dict:
    return {"claim": text, "supported": supported, "evidence": evidence}


@pytest.fixture
def verdicts(monkeypatch):
    def _verdicts(*replies: dict) -> FakeProvider:
        provider = FakeProvider([json.dumps(reply) for reply in replies])
        monkeypatch.setitem(gateway.PROVIDERS, "fake", lambda: provider)
        return provider

    return _verdicts


def test_each_sentence_is_checked_against_what_it_cites() -> None:
    assert sentences_cited(ANSWER) == [
        ("You need 75% attendance.", 1),
        ("You may appeal to the Dean within 7 days.", 2),
    ]


async def test_claims_and_citations_are_judged(verdicts) -> None:
    model = verdicts(
        {"claims": [claim("75% is needed", True, "at least 75% attendance"),
                    claim("7 days to appeal", False)]},
        {"supported": True, "evidence": "at least 75% attendance"},
        {"supported": False, "evidence": ""},
    )  # fmt: skip

    judged = await judge_answer(ANSWER, PASSAGES)

    assert [c.supported for c in judged.claims] == [True, False]
    assert (judged.faithfulness, judged.fully_supported) == (0.5, False)
    assert judged.citations == [(1, True), (2, False)]
    assert "within 7 days" in model.calls[0][0].content


# A "supported" verdict must quote words that stand in the passage (EVALS section 7).
async def test_a_verdict_with_an_invented_quote_does_not_count(verdicts) -> None:
    verdicts(
        {"claims": [claim("7 days to appeal", True, "within 7 days of the grade")]},
        {"supported": True, "evidence": "within 7 days"},
        {"supported": True, "evidence": "An appeal goes to the Dean."},
    )

    judged = await judge_answer(ANSWER, PASSAGES)

    assert judged.claims[0].supported is False
    assert judged.citations == [(1, False), (2, True)]


async def test_a_judge_that_gives_no_json_leaves_the_case_unjudged(verdicts) -> None:
    verdicts({"nonsense": 1})

    assert await judge_answer(ANSWER, PASSAGES) is None


# No claims is no verdict, not a clean one.
async def test_a_judge_that_names_no_claim_leaves_the_case_unjudged(verdicts) -> None:
    verdicts({"claims": []}, {"supported": False}, {"supported": False})

    assert await judge_answer(ANSWER, PASSAGES) is None


# One letter or one word stands in any passage.
async def test_a_quote_too_short_to_show_anything_does_not_count(verdicts) -> None:
    verdicts(
        {"claims": [claim("7 days to appeal", True, "a")]},
        {"supported": True, "evidence": "Dean"},
        {"supported": True, "evidence": "ppeal goes to th"},
    )

    judged = await judge_answer(ANSWER, PASSAGES)

    assert judged.claims[0].supported is False
    assert judged.citations == [(1, False), (2, False)]


def test_a_range_of_citations_is_read_as_each_passage() -> None:
    assert sentences_cited("A is true [1-3].") == [("A is true.", n) for n in (1, 2, 3)]
