"""The labelling tool: check drafts and add cases (PR 3.1.2)."""

from datetime import date

import pytest
from golden_cases import case

from evals.label import (
    ask_case,
    ask_picks,
    ask_quote,
    interleave,
    new_case_id,
    propose_must_contain,
    review,
)
from evals.schema import GoldenCase
from scripts import label as command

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


# An empty answer must not end the session and lose the place.
def test_an_answer_that_would_break_the_case_is_asked_again() -> None:
    (only,) = run([draft(1)], "e", "", "m", "", "y")

    assert only.status == "verified" and only.question == "Question 1?"


def typed(*answers):
    values = iter(answers)
    return lambda _: next(values)


def test_a_quote_must_be_in_the_passage() -> None:
    passage = "Hostel fee:\nRs 3800 per semester."

    assert (
        ask_quote(passage, typed("not in it at all", "Hostel fee: Rs 3800"))
        == "Hostel fee: Rs 3800"
    )
    assert ask_quote(passage, typed("")) == passage


def test_only_listed_passages_can_be_picked() -> None:
    assert ask_picks(3, typed("0", "4", "x", "3,1")) == [3, 1]


def test_a_wrong_category_or_cohort_is_asked_again() -> None:
    answers = typed(
        "", "sports, fee", "", "en", "3800", "fees, fee", "MPhil,regular,202607", "en",
        "3800", "fees, fee", "", "en",
    )  # fmt: skip
    spans = draft(1).gold_spans

    added = ask_case("Hostel fee?", spans, [draft(1)], answers, TODAY)

    assert (added.case_id, added.category, added.cohort) == ("fees-0002", "fees", None)


def test_both_searches_are_shown() -> None:
    assert interleave([1, 2, 3, 4], [5, 2, 6], 4) == [1, 5, 2, 3]


# A broken line in a file must not vanish when a case is added.
async def test_adding_a_case_leaves_a_broken_file_alone(tmp_path, monkeypatch) -> None:
    lines = draft(1).model_dump_json() + "\n" + '{"case_id": "fees-0002"}\n'
    (tmp_path / "fees.jsonl").write_text(lines, encoding="utf-8")
    monkeypatch.setattr(command, "GOLDEN_DIR", tmp_path)

    with pytest.raises(SystemExit, match="fees.jsonl:2"):
        await command.add_case(None, "Hostel fee?")

    assert (tmp_path / "fees.jsonl").read_text(encoding="utf-8") == lines
