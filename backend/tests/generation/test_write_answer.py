"""An answer is shown only with citations that exist, or as NOT_FOUND (PR 5.2.3, G9)."""

import pytest

from app.generation.public import Source, office_for, say, write_answer
from app.llm_gateway import gateway
from app.llm_gateway.models import ChatMessage
from app.llm_gateway.providers import FakeProvider
from app.retrieval.public import Cohort

MESSAGES = [ChatMessage(role="user", content="Minimum attendance?")]
SOURCES = [
    Source(words) for words in ("Applies from 2022.", "A student needs 75% attendance.", "Laundry.")
]


@pytest.fixture
def replies(monkeypatch):
    def _replies(text: str) -> None:
        provider = FakeProvider([text])
        monkeypatch.setitem(gateway.PROVIDERS, "fake", lambda: provider)

    return _replies


async def test_a_cited_answer_keeps_the_passages_it_cites(replies) -> None:
    replies("You need 75% [2]. It applies from 2022 [1, 2].")

    written = await write_answer(MESSAGES, SOURCES[:3], "", "en")

    assert (written.status, written.cited) == ("answered", [2, 1])
    assert written.text.startswith("You need 75%") and written.verified


@pytest.mark.parametrize("reply", ["NOT_FOUND", " NOT_FOUND.\n", "not_found"])
async def test_the_model_may_say_it_is_not_there(replies, reply: str) -> None:
    replies(reply)

    written = await write_answer(MESSAGES, SOURCES[:3], "", "en")

    assert (written.status, written.cited) == ("not_found", [])


# No citation, or one that names no passage: the text is not shown, the sources are.
@pytest.mark.parametrize("reply", ["You need 75%.", "You need 75% [4].", "75% [1] [0].", ""])
async def test_an_answer_that_cannot_be_checked_is_withheld(replies, reply: str) -> None:
    replies(reply)

    written = await write_answer(MESSAGES, SOURCES[:3], "", "en")

    assert (written.status, written.cited) == ("could_not_verify", [1, 2, 3])
    assert written.text == say("unchecked", "en")


async def test_without_a_model_the_student_gets_the_passages(monkeypatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "down")

    written = await write_answer(MESSAGES, SOURCES[:2], "", "hi-Latn")

    assert (written.status, written.cited) == ("could_not_verify", [1, 2])
    assert written.text == say("no_model", "hi-Latn")


@pytest.mark.parametrize(
    ("question", "cohort", "office", "email"),
    [
        ("What is the laundry fee?", Cohort("BTech"), "Academics", "office_academics_ug"),
        ("Can I defer a course?", Cohort("MTech"), "Academics", "office_academics_pg"),
        ("How do I change my hostel room?", Cohort("BTech"), "Students", "office_students"),
        ("Fees of the online MBA?", Cohort(), "Executive Education", "office_eep"),
        ("Exam dates?", Cohort("MTech", "executive"), "Executive Education", "office_eep"),
    ],
)
def test_the_office_card_names_who_to_ask(question, cohort, office, email) -> None:
    card = office_for(question, cohort)

    assert office in card["name"] and card["email"] == f"{email}@iitj.ac.in"


def test_fixed_messages_exist_in_every_language() -> None:
    for lang in ("en", "hi", "hi-Latn"):
        for key in ("unchecked", "no_model", "personal", "off_topic", "chit_chat"):
            assert say(key, lang)
        assert "X (y@iitj.ac.in)" in say("not_found", lang, contact="X (y@iitj.ac.in)")


# A spent budget is like a model that is down: the student still gets the passages.
async def test_a_spent_budget_gives_the_passages(monkeypatch) -> None:
    class Paid(FakeProvider):
        name = "paid"  # stand-ins cost nothing and are never held back

    monkeypatch.setitem(gateway.PROVIDERS, "paid", Paid)
    monkeypatch.setenv("LLM_PROVIDER", "paid")
    monkeypatch.setenv("LLM_DAILY_BUDGET_USD", "0")

    written = await write_answer(MESSAGES, SOURCES[:2], "", "en")

    assert (written.status, written.cited) == ("could_not_verify", [1, 2])
    assert written.text == say("no_model", "en")


# The number is in passage 2, but the answer cites passage 3 for it.
async def test_a_fact_the_cited_passage_does_not_state_withholds_the_answer(replies) -> None:
    replies("You need 75% [3].")

    written = await write_answer(MESSAGES, SOURCES, "", "en")

    assert (written.status, written.cited) == ("could_not_verify", [1, 2, 3])
    assert written.text == say("unchecked", "en") and not written.verified
    assert written.draft == "You need 75% [3]."  # kept for review, never shown


# The batch and the rule dates come from code, not from a passage.
async def test_what_code_told_the_model_may_be_repeated(replies) -> None:
    replies("It is 75% [2].\nApplies to: students who joined in July 2025.")

    written = await write_answer(MESSAGES, SOURCES, "joined July 2025", "en")

    assert written.status == "answered" and written.verified


# "[1-2]" cites both passages.
async def test_a_range_of_passages_may_be_cited(replies) -> None:
    replies("You need 75% [1-2].")

    written = await write_answer(MESSAGES, SOURCES, "", "en")

    assert (written.status, written.cited) == ("answered", [1, 2])
