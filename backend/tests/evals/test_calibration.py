"""How well the judge agrees with a person, before it is trusted (EVALS section 7)."""

import pytest

from evals.calibration import agreement, labelled_pairs


# The worked example: both yes 36, judge only 4, person only 2, both no 8.
def test_agreement_and_kappa_of_the_example() -> None:
    pairs = [(True, True)] * 36 + [(True, False)] * 4 + [(False, True)] * 2 + [(False, False)] * 8

    found = agreement(pairs)

    assert (found.labelled, found.agreed) == (50, 0.88)
    assert found.kappa == pytest.approx(0.65, abs=0.005)
    assert found.passes


def test_a_judge_that_says_yes_to_everything_has_no_kappa() -> None:
    found = agreement([(True, True)] * 9 + [(True, False)])

    assert found.kappa == 0.0 and not found.passes


def test_only_claims_a_person_has_labelled_are_counted() -> None:
    lines = [
        '{"claim": "a", "judge": true, "human": false}',
        '{"claim": "b", "judge": true, "human": null}',
        "",
    ]

    assert labelled_pairs(lines) == [(True, False)]


# EVALS section 7 asks for 50 labels before the judge is trusted.
def test_a_handful_of_labels_proves_nothing() -> None:
    assert not agreement([(True, True), (False, False)]).passes
