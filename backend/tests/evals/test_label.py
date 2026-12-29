"""The labelling tool: check drafts and add cases (PR 3.1.2)."""

from datetime import date

from golden_cases import case

from evals.label import new_case_id, propose_must_contain, review
from evals.schema import GoldenCase

TODAY = date(2026, 12, 29)


def draft(number: int) -> GoldenCase:
    return GoldenCase(**case(case_id=f"fees-{number:04d}", question=f"Question {number}?"))


def run(cases, *answers):
    typed, saved = iter(answers), []
    review(cases, lambda _: next(typed), lambda _: None, lambda left: saved.append(left), TODAY)
    return saved[-1] if saved else cases


def test_yes_verifies_with_reviewer_and_day() -> None:
    (only,) = run([draft(1)], "y")

    assert (only.status, only.reviewer, only.verified_at) == ("verified", "owner", TODAY)


def test_no_removes_skip_keeps_and_quit_stops() -> None:
    left = run([draft(1), draft(2), draft(3)], "n", "s", "q")

    assert [(item.case_id, item.status) for item in left] == [
        ("fees-0002", "draft"),
        ("fees-0003", "draft"),
    ]


# A wrong detail is corrected before the case counts.
def test_the_question_and_the_facts_can_be_corrected() -> None:
    (only,) = run([draft(1)], "e", "Better question?", "m", "3900, 2026-11-30", "y")

    assert only.question == "Better question?"
    assert only.must_contain == ["3900", "2026-11-30"] and only.status == "verified"


def test_a_verified_case_is_not_asked_about_again() -> None:
    (verified,) = run([draft(1)], "y")

    assert run([verified]) == [verified]


def test_amounts_dates_and_percentages_are_proposed() -> None:
    passage = "Pay Rs 3,800 by 30th November 2026 (late: 05.12.2026). Attendance 75% in clause 4."

    assert propose_must_contain(passage) == ["3800", "2026-11-30", "2026-12-05", "75%"]


def test_a_new_case_gets_the_next_number_of_its_category() -> None:
    assert new_case_id("fees", [draft(1), draft(7)]) == "fees-0008"
    assert new_case_id("hostel", [draft(1)]) == "hostel-0001"
