"""What can be told from the words alone, without a model (PR 5.1.2 and 5.1.3)."""

from datetime import date

import pytest

from app.retrieval.public import Cohort
from app.understanding.cohort import clarify_for, override
from app.understanding.intent import is_chit_chat, is_personal, rule_intent

TODAY = date(2026, 12, 29)


@pytest.mark.parametrize(
    "message",
    [
        "What is my attendance?",
        "show my CGPA",
        "my fee dues please",
        "What are my end sem marks?",
        "How much fee do I owe the institute?",
        "my fee status",
        "my roll no",
        "my pending fees",
        "मेरी उपस्थिति कितनी है",
    ],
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
        "mera attendance kam hai to exam de sakta hu kya",
        "my attendance is below 75%, can I sit in the exam?",
        "my cgpa is 6.5, am I eligible for branch change?",
        "my CGPA is below 5, will I be terminated?",
        "how can I get my transcript",
        "mera hostel room kaise milega",
        "what is the fine if my dues are not paid",
        "when will my results be declared",
        "mera result kab aayega",
        "my grades were wrong, how to appeal",
        "what is my hostel allotment process",
        "अगर मेरी उपस्थिति कम है तो क्या होगा",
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
        ("can a BTech student take MTech courses", {"program": "BTech"}),
        ("BTech or MTech fee", {}),  # two programmes: not an override
        ("fee for 2026-27", {}),  # an academic year is not a joining year
        ("2022-2026 batch ka attendance rule", {"joined": 202207}),
        ("2021-25 batch fee", {"joined": 202107}),
        ("what is the last date for admission 2026", {}),
        ("I joined the hostel in 2025, what are its rules?", {}),
        ("rules for students admitted before 2020", {}),
        ("I joined IIT Jodhpur in 2023", {"joined": 202307}),
        ("And for someone who joined B.Tech in 2017?", {"program": "BTech", "joined": 201707}),
        ("I joined the M.Tech programme in January 2025", {"program": "MTech", "joined": 202501}),
        ("my batch is 2023", {"joined": 202307}),
        ("2023 wale students ka attendance rule", {"joined": 202307}),
        ("July 2023", {"joined": 202307}),
        ("is attendance checked on a regular basis?", {}),
        ("contact of the executive engineer", {}),
        ("executive committee members", {}),
        ("I am a regular student", {"mode": "regular"}),
        ("fee of executive M.Tech", {"program": "MTech", "mode": "executive"}),
        ("can I take PhD level courses?", {}),
        ("can I register for an MSc elective?", {}),
        ("B-Tech fee", {"program": "BTech"}),
        ("BTechs ka fee", {"program": "BTech"}),
        ("M-Tech fee", {"program": "MTech"}),
        ("fee for BS MS dual degree", {"program": "BS"}),
        ("BS ka fee kitna hai", {"program": "BS"}),
        ("I am a BS in AI student", {"program": "BS"}),
    ],
)
def test_a_cohort_named_by_the_student_overrides_the_profile(message, expected) -> None:
    assert override(message, message, []) == expected


# The model may repeat an earlier programme, but it can never bring in one nobody typed.
def test_the_rewrite_alone_cannot_change_the_cohort() -> None:
    standalone = "What is the hostel fee for PhD students?"

    assert override("and the mess?", standalone, []) == {}
    assert override("and the mess?", standalone, ["hostel fee for PhD?"]) == {"program": "PhD"}
    later = "What is the hostel fee for executive MBA students of the 2023 batch?"
    earlier = ["executive MBA fee for the 2023 batch"]
    kept = {"program": "MBA", "mode": "executive", "joined": 202307}
    assert override("and the hostel fee?", later, earlier) == kept


def test_the_clarify_question_asks_for_what_is_missing() -> None:
    programme = clarify_for(Cohort(), TODAY)
    joined = clarify_for(Cohort("MTech"), TODAY)

    offered = [option["cohort_patch"]["program"] for option in programme["options"]]
    assert {"BTech", "BS", "MTech", "PhD", "PGD"} <= set(offered)
    assert joined["options"][0] == {"label": "July 2026", "cohort_patch": {"joined": 202607}}
    assert joined["options"][1]["cohort_patch"] == {"joined": 202601}
    assert "type" in joined["question"]
    # Never a joining month that has not come yet.
    early = clarify_for(Cohort("MTech"), date(2027, 3, 1))["options"]
    assert early[0]["cohort_patch"] == {"joined": 202701}
    assert clarify_for(Cohort("MTech", "regular", 202507), TODAY) is None
