"""Correctness, refusal, clarify and parity, on the worked examples of EVALS section 3 (PR 5.4)."""

import pytest

from evals.answer_metrics import clarify_scores, items_found, parity_gap, refusal_scores, states


@pytest.mark.parametrize(
    ("item", "answer"),
    [
        ("2026-11-30", "Major exams run from 30th November to 6th December 2026 [1]."),
        ("2026-12-06", "Major exams run from 30th November to 6th December 2026 [1]."),
        ("3800", "The fee is Rs 3,800 [1]."),
        ("75%", "You need 75 per cent [1]."),
        ("15 days", "Apply within 15 days [1]."),
        ("no longer linked", "Grades are No Longer  Linked to attendance."),
        ("studentcounsellor@iitj.ac.in", "Write to StudentCounsellor@iitj.ac.in."),
    ],
)
def test_an_expected_fact_is_found_however_it_is_written(item: str, answer: str) -> None:
    assert states(item, answer)


@pytest.mark.parametrize(
    ("item", "answer"),
    [
        ("3600", "The fee is Rs 3,800 [1]."),
        ("75%", "You need 175% [1]."),
        ("2026-11-30", "Exams start on 30 November 2025 [1]."),
        ("2026-11-30", "Exams start on 3 November 2026 [1]."),
        ("no longer linked", "Grades are linked to attendance."),
    ],
)
def test_a_fact_the_answer_does_not_give_is_not_found(item: str, answer: str) -> None:
    assert not states(item, answer)


def test_a_case_scores_the_share_of_items_and_names_its_traps() -> None:
    found = items_found(["3800", "15 days"], ["3600"], "Rs 3,800, not Rs 3,600.")

    assert (found.score, found.traps) == (0.5, ["3600"])


def rows(expected: str, status: str, count: int) -> list[dict]:
    return [{"expected": expected, "status": status}] * count


# EVALS 3.5: 36 of 40 refused, 8 of 160 refused wrongly.
def test_refusal_accuracy_recall_and_false_refusals() -> None:
    cases = rows("not_found", "not_found", 30) + rows("refused", "refused", 6)
    cases += rows("personal", "answered", 4)
    cases += rows("answered", "could_not_verify", 8) + rows("answered", "answered", 152)

    scores = refusal_scores(cases)

    assert scores == {"refusal_accuracy": 0.94, "refusal_recall": 0.9, "false_refusal_rate": 0.05}


# EVALS 3.6: 42 of 50 traps clarified, 3 of 100 clear cases asked needlessly.
def test_clarify_accuracy_and_over_clarify_rate() -> None:
    cases = rows("clarify", "clarify", 42) + rows("clarify", "answered", 8)
    cases += rows("answered", "answered", 97) + rows("answered", "clarify", 3)

    assert clarify_scores(cases) == {"clarify_accuracy": 0.84, "over_clarify_rate": 0.03}


# EVALS 3.7: English 91%, Hindi 84% is a gap of 7 points.
def test_the_parity_gap_is_english_minus_the_weakest_language() -> None:
    by_language = {"en": 0.91, "hi": 0.84, "hinglish": 0.90}

    assert parity_gap(by_language) == pytest.approx(0.07)
    assert parity_gap({"en": 0.9}) is None


# A citation or list number is not a fact of the answer, and a percentage needs its sign.
@pytest.mark.parametrize(
    ("item", "answer"),
    [
        ("5", "You get 3 days [5]."),
        ("3", "Rooms are:\n1. single\n2. double\n3. shared"),
        ("75%", "The fee is Rs 75 [1]."),
        ("2026-11-30", "Exams are on 30 November 2027 (academic year 2026-27) [1]."),
    ],
)
def test_a_marker_a_bare_number_or_another_year_does_not_count(item: str, answer: str) -> None:
    assert not states(item, answer)


@pytest.mark.parametrize("answer", ["75% [1].", "75 प्रतिशत [1]।", "at least 75 percent [1]"])
def test_a_percentage_is_found_with_its_unit(answer: str) -> None:
    assert states("75%", answer)


# A wrong date is wrong with or without its year.
def test_a_date_trap_is_caught_without_its_year_but_not_in_another_year() -> None:
    assert items_found([], ["2026-11-30"], "Exams are on 30th November.").traps
    assert not items_found([], ["2026-11-30"], "Exams are on 30 November 2027.").traps
