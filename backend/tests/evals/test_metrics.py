"""Retrieval metrics, checked against the worked example of EVALS section 2 (PR 3.2.2)."""

import pytest

from evals.metrics import hit_at, mean, ndcg_at, recall_at, reciprocal_rank

# The three questions of EVALS section 2: gold chunks and the ranked list returned.
CASES = [
    ({"A"}, list("AXYZW")),
    ({"B", "C"}, list("XBYZC")),
    ({"D"}, list("XYZDW")),
]


def over_cases(metric, *k) -> float:
    return mean(metric(gold, ranked, *k) for gold, ranked in CASES)


def test_recall() -> None:
    assert over_cases(recall_at, 3) == pytest.approx(0.50)
    assert over_cases(recall_at, 5) == pytest.approx(1.00)


def test_hit() -> None:
    assert over_cases(hit_at, 1) == pytest.approx(1 / 3)
    assert over_cases(hit_at, 5) == 1.0


def test_mean_reciprocal_rank() -> None:
    assert over_cases(reciprocal_rank) == pytest.approx(0.583, abs=0.001)


def test_ndcg() -> None:
    assert over_cases(ndcg_at, 5) == pytest.approx(0.685, abs=0.001)


def test_nothing_found_scores_zero() -> None:
    assert recall_at({"A"}, [], 10) == reciprocal_rank({"A"}, ["B"]) == ndcg_at({"A"}, [], 10) == 0
    assert mean([]) == 0
