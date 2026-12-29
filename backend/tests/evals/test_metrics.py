"""Retrieval metrics, checked against the worked example of EVALS section 2 (PR 3.2.2)."""

import pytest

from evals.metrics import hit_at, mean, ndcg_at, recall_at, reciprocal_rank

# The three questions of EVALS section 2: the needed passages (each the set of chunks that hold it)
# and the ranked list returned.
CASES = [
    ([{"A"}], list("AXYZW")),
    ([{"B"}, {"C"}], list("XBYZC")),
    ([{"D"}], list("XYZDW")),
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
    spans = [{"A"}]
    assert recall_at(spans, [], 10) == reciprocal_rank(spans, ["B"]) == ndcg_at(spans, [], 10) == 0
    assert mean([]) == 0


# A quote that two chunks hold is one passage: either chunk answers the question.
def test_two_copies_of_a_passage_count_once() -> None:
    spans, ranked = [{"A", "B"}], list("AXB")

    assert recall_at(spans, ranked, 1) == 1.0
    assert ndcg_at(spans, ranked, 10) == pytest.approx(1.0)


# A passage whose quote no chunk holds any more cannot be found, so it counts against the run.
def test_a_passage_without_a_chunk_is_a_miss() -> None:
    spans = [{"A"}, set()]

    assert recall_at(spans, ["A"], 10) == 0.5
    assert ndcg_at(spans, ["A"], 10) < 1.0
    assert recall_at([set()], ["A"], 10) == hit_at([set()], ["A"], 10) == 0
    assert reciprocal_rank([set()], ["A"]) == ndcg_at([set()], ["A"], 10) == 0


def test_one_chunk_that_holds_two_passages_is_a_perfect_first_result() -> None:
    spans = [{"A"}, {"A"}]

    assert recall_at(spans, ["A"], 10) == 1.0
    assert ndcg_at(spans, ["A", "X"], 10) == pytest.approx(1.0)
    assert ndcg_at(spans, ["X", "A"], 10) < 1.0
