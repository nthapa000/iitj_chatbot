"""The shape of a golden case (EVALS section 4.1, PR 3.1.1)."""

import pytest
from golden_cases import case
from pydantic import ValidationError

from evals.schema import GoldenCase

VERIFIED = {"status": "verified", "reviewer": "owner", "verified_at": "2026-12-29"}
NO_GOLD = {"must_contain": [], "gold_spans": []}


def test_a_draft_and_a_verified_case_are_accepted() -> None:
    assert GoldenCase(**case()).status == "draft"
    assert GoldenCase(**case(**VERIFIED)).reviewer == "owner"


@pytest.mark.parametrize(
    "changes",
    [
        {"gold_spans": []},  # an answer without the passage that holds it
        {"must_contain": []},
        {"status": "verified"},  # by whom and when
        {"expected_status": "not_found", **NO_GOLD},  # which office to ask
        {"expected_status": "personal"},  # has gold passages
        {"type": "multi_turn"},  # no earlier turns
        {"category": "sports"},
        {"case_id": "Fees 1"},
        {"answer": "3800"},  # unknown field
        {"cohort": {"program": "MPhil", "joined": 202607}},
    ],
)
def test_a_case_that_cannot_be_scored_is_rejected(changes) -> None:
    with pytest.raises(ValidationError):
        GoldenCase(**case(**changes))


def test_a_refusal_needs_no_gold_passage() -> None:
    GoldenCase(**case(expected_status="refused", type="injection", **NO_GOLD))
    GoldenCase(**case(expected_status="not_found", office="academics", **NO_GOLD))
