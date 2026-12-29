"""The gates: a metric under its minimum or too far below the baseline is flagged (PR 3.2.4)."""

from evals.gates import check, load_gates


def test_the_gate_file_holds_the_recall_gate_of_the_spec() -> None:
    gate = load_gates()["retrieval"]["recall@10"]

    assert (gate.minimum, gate.max_drop, gate.enforced) == (0.90, 0.02, False)


def test_a_three_point_drop_is_flagged() -> None:
    gates = load_gates()["retrieval"]

    (failure,) = check(gates, {"recall@10": 0.91}, {"recall@10": -0.03})

    assert "dropped 3.0 points" in failure.message and not failure.enforced


def test_under_the_minimum_is_flagged_and_a_good_run_is_not() -> None:
    gates = load_gates()["retrieval"]

    assert "under 0.90" in check(gates, {"recall@10": 0.5}, {})[0].message
    assert check(gates, {"recall@10": 0.95}, {"recall@10": -0.01}) == []
