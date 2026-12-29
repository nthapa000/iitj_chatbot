"""From a chat message to a clean search request (PR 5.1.1 to 5.1.3)."""

from pathlib import Path

import pytest

from app.llm_gateway import gateway
from app.memory.public import Turn
from app.retrieval.public import Cohort
from app.understanding.public import understand

REPLIES = Path(__file__).parents[1] / "fixtures" / "llm" / "understanding"
KNOWN = Cohort("BTech", "regular", 202507)
BEFORE = [Turn("What is the hostel fee for BTech?", "Rs 3800 per semester.")]
ABOUT_FEES = "They asked about hostel fees."


def recorded(name: str):
    provider = gateway.get_provider("fake")
    provider.replies = [(REPLIES / f"{name}.json").read_text(encoding="utf-8")]
    return provider


async def test_a_follow_up_becomes_a_standalone_question() -> None:
    provider = recorded("phd_follow_up")

    found = await understand("aur PhD walon ke liye?", BEFORE, "", KNOWN)

    assert found.standalone == "What is the hostel fee for PhD students?"
    assert (found.lang, found.intent) == ("hi-Latn", "fee")
    assert found.cohort == Cohort("PhD", "regular", 202507) and found.clarify is None
    sent = provider.calls[-1][-1].content
    assert "hostel fee for BTech" in sent and "aur PhD walon ke liye?" in sent


async def test_a_clear_first_question_needs_no_model() -> None:
    provider = recorded("phd_follow_up")

    found = await understand("What is the minimum attendance required?", [], "", KNOWN)

    assert provider.calls == [] and found.standalone == "What is the minimum attendance required?"
    assert (found.intent, found.lang, found.cohort) == ("rule", "en", KNOWN)


# Hindi written in English letters is not English: the search needs it rewritten.
async def test_hinglish_and_an_unknown_cohort_go_to_the_model() -> None:
    provider = recorded("phd_follow_up")

    await understand("hostel fee kitni hai batao", [], "", KNOWN)
    await understand("What is the minimum attendance required?", [], "", Cohort())

    assert len(provider.calls) == 2


async def test_personal_questions_and_greetings_stop_here_without_a_model() -> None:
    provider = recorded("phd_follow_up")

    personal = await understand("what is my CGPA", [], "", KNOWN)
    greeting = await understand("hello", BEFORE, "", KNOWN)

    assert (personal.intent, greeting.intent) == ("personal", "chit_chat")
    assert provider.calls == []


async def test_the_model_can_ask_for_the_missing_cohort() -> None:
    reply = (
        '{"standalone": "What CGPA is needed for branch change?", "lang": "en",'
        ' "intent": "rule", "needs_clarification": true}'
    )
    gateway.get_provider("fake").replies = [reply]

    found = await understand("CGPA for branch change?", [], "", Cohort())

    assert found.clarify["question"] == "Which programme are you in?"


# No model, or a model that talks nonsense: search with the student's own words.
async def test_without_a_model_the_raw_message_is_searched(monkeypatch) -> None:
    for provider in ("down", "fake"):  # the fake's stub reply is not JSON
        monkeypatch.setenv("LLM_PROVIDER", provider)
        gateway.get_settings.cache_clear()

        found = await understand("होस्टल की फीस कितनी है", [], "", KNOWN)

        assert found.standalone == "होस्टल की फीस कितनी है" and found.lang == "hi"
        assert found.fallback and found.clarify is None


# The summary of one subject would only confuse the next.
async def test_a_new_subject_is_noticed() -> None:
    reply = '{"standalone": "Where is the library?", "lang": "en", "intent": "contact"}'
    gateway.get_provider("fake").replies = [reply]

    found = await understand("Where is the library?", BEFORE, ABOUT_FEES, KNOWN)
    recorded("phd_follow_up")
    same = await understand("aur PhD walon ke liye?", BEFORE, ABOUT_FEES, KNOWN)

    assert found.new_topic and not same.new_topic


@pytest.mark.parametrize(
    "message",
    [
        "attendance kam ho toh exam allowed",
        "exam dena allowed agar attendance low ho",
        "fees bharne last date",
        "kripya hostel fees bataiye",
        "can I sit in the exam with low attendance",  # about the student: the model reads it
    ],
)
async def test_these_are_not_clear_enough_to_skip_the_model(message: str) -> None:
    provider = recorded("phd_follow_up")

    await understand(message, [], "", KNOWN)

    assert len(provider.calls) == 1


# Fields we do not use must not cost us the rewrite.
async def test_odd_extra_fields_do_not_lose_the_rewrite() -> None:
    reply = (
        '{"standalone": "Hostel fee for PhD students?", "lang": "en", "intent": "fee",'
        ' "filters": null, "keywords": "fee"}'
    )
    gateway.get_provider("fake").replies = [reply]

    found = await understand("and for PhD?", BEFORE, "", KNOWN)

    assert found.standalone == "Hostel fee for PhD students?" and not found.fallback


async def test_the_summary_is_kept_when_no_model_could_read_the_message() -> None:
    found = await understand("Is it refundable?", BEFORE, ABOUT_FEES, KNOWN)

    assert found.fallback and not found.new_topic
