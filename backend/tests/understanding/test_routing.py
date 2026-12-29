"""What can be told from the words alone, without a model (PR 5.1.2 and 5.1.3)."""

from datetime import date

import pytest

from app.retrieval.public import Cohort
from app.understanding.cohort import clarify_for, override
from app.understanding.intent import is_chit_chat, is_personal, rule_intent

TODAY = date(2026, 12, 29)


@pytest.mark.parametrize(
    "message",
    ["What is my attendance?", "show my CGPA", "mera result kab aayega", "my fee dues please"],
)
def test_a_question_about_the_students_own_records_is_personal(message: str) -> None:
    assert is_personal(message)


# "my batch" or "my attendance requirement" asks about a rule, which we can answer.
@pytest.mark.parametrize(
    "message",
    [
        "What is the minimum attendance for my batch?",
        "what is my attendance requirement",
        "How is CGPA calculated?",
        "rules for my result re-evaluation",
    ],
)
def test_a_question_about_a_rule_is_not_personal(message: str) -> None:
    assert not is_personal(message)


@pytest.mark.parametrize(
    ("message", "chat"),
    [("hi", True), ("Thank you!", True), ("namaste", True), ("hi, what is the hostel fee", False)],
)
def test_a_greeting_alone_is_chit_chat(message: str, chat: bool) -> None:
    assert is_chit_chat(message) is chat


@pytest.mark.parametrize(
    ("message", "intent"),
    [
        ("hostel fee for M.Tech", "fee"),
        ("when is the last date to register", "date"),
        ("whom do I email about hostels", "contact"),
        ("can I change my branch", "rule"),
    ],
)
def test_the_intent_without_a_model(message: str, intent: str) -> None:
    assert rule_intent(message) == intent


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("aur PhD walon ke liye?", {"program": "PhD"}),
        ("fee for m. tech students", {"program": "MTech"}),
        ("executive MBA fee", {"program": "MBA", "mode": "executive"}),
        ("rules for the 2023 batch", {"joined": 202307}),
        ("I joined in January 2025", {"joined": 202501}),
        ("can a BTech student take MTech courses", {}),  # two programmes: not an override
        ("fee for 2026-27", {}),  # an academic year is not a joining year
    ],
)
def test_a_cohort_named_by_the_student_overrides_the_profile(message, expected) -> None:
    assert override(message, message, []) == expected


# The model may repeat an earlier programme, but it can never bring in one nobody typed.
def test_the_rewrite_alone_cannot_change_the_cohort() -> None:
    standalone = "What is the hostel fee for PhD students?"

    assert override("and the mess?", standalone, []) == {}
    assert override("and the mess?", standalone, ["hostel fee for PhD?"]) == {"program": "PhD"}


def test_the_clarify_question_asks_for_what_is_missing() -> None:
    programme = clarify_for(Cohort(), TODAY)
    joined = clarify_for(Cohort("MTech"), TODAY)

    assert {"program": "MTech"} in [option["cohort_patch"] for option in programme["options"]]
    assert joined["options"][0] == {"label": "July 2026", "cohort_patch": {"joined": 202607}}
    assert joined["options"][-1]["cohort_patch"] == {"joined": 202107}
    assert clarify_for(Cohort("MTech", "regular", 202507), TODAY) is None
