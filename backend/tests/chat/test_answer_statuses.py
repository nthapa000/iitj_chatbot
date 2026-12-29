"""Every status an answer can end with (PR 5.2.2 and 5.2.3), with fake providers."""

import json

from chat_fakes import PASSAGE, Remembered

QUESTION = "What is the minimum attendance?"


def rewritten(intent: str, ask_cohort: bool = False) -> str:
    reply = {"standalone": QUESTION, "lang": "en", "intent": intent}
    return json.dumps(reply | {"needs_clarification": ask_cohort})


def test_answered_with_a_citation_built_by_code(ask, found, replies, remembered) -> None:
    replies("You need 75% [1].")

    text, final, _ = ask(QUESTION, cohort={"program": "MTech", "joined": 202507})

    assert final["status"] == "answered" and final["verified"] is False
    assert final["citations"] == [
        {
            "n": 1,
            "chunk_id": str(PASSAGE.chunk_id),
            "title": "PG Regulations",
            "page": 14,
            "section": "6.3 Attendance",
            "published": "2023-02-20",
            "official_url": "https://iitj.ac.in/r.pdf",
        }
    ]
    assert final["cohort_used"] == {"program": "MTech", "mode": None, "joined": 202507}
    assert remembered.stored == [(QUESTION, text)]


def test_the_model_is_given_the_passages_and_the_student(ask, found, replies) -> None:
    model = replies("You need 75% [1].")

    ask(QUESTION, cohort={"program": "MTech", "joined": 202507}, lang="hi")

    prompt = model.calls[-1][1].content
    assert "programme MTech; joined July 2025" in prompt and "Reply in: Hindi" in prompt
    assert "A student needs 75% attendance." in prompt and QUESTION in prompt


# Nothing retrieved: no model is asked to answer, and the office is named.
def test_nothing_found_names_the_office(ask, found, replies) -> None:
    found()
    model = replies("should not be called")

    text, final, events = ask("What is the laundry fee?")

    assert final["status"] == "not_found" and final["citations"] == []
    assert final["office"]["email"].endswith("@iitj.ac.in")
    assert final["office"]["name"] in text and final["office"]["email"] in text
    # The rewrite model ran (the batch is unknown); no answer was asked for.
    assert "sources" not in dict(events)
    assert all("[PASSAGES]" not in call[-1].content for call in model.calls)


def test_the_model_finding_no_answer_names_the_office(ask, found, replies) -> None:
    replies("NOT_FOUND")

    text, final, _ = ask(QUESTION)

    assert final["status"] == "not_found" and final["office"] and "NOT_FOUND" not in text


def test_an_uncited_answer_is_not_shown(ask, found, replies) -> None:
    replies("You need 80% attendance.")

    text, final, _ = ask(QUESTION)

    assert final["status"] == "could_not_verify" and "80%" not in text
    assert [citation["n"] for citation in final["citations"]] == [1]


def test_without_a_model_the_sources_are_still_given(ask, found, monkeypatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "down")

    _, final, _ = ask(QUESTION)

    assert final["status"] == "could_not_verify" and final["citations"]


def test_a_missing_batch_is_asked_for_before_searching(ask, found, replies, remembered) -> None:
    asked = found(PASSAGE)
    replies(rewritten("rule", ask_cohort=True))

    text, final, _ = ask(QUESTION)

    assert final["status"] == "clarify" and final["clarify"]["options"]
    assert text == final["clarify"]["question"] and asked == []
    assert remembered.stored == [(QUESTION, text)]


def test_the_students_own_record_goes_to_the_erp(ask, found, replies, remembered) -> None:
    asked = found(PASSAGE)
    model = replies("should not be called")

    _, final, _ = ask("What is my attendance?")

    assert final["status"] == "personal" and final["erp_link"] == "https://erp.iitj.ac.in"
    assert asked == [] and model.calls == [] and remembered.stored == []


def test_a_question_about_something_else_is_declined(ask, found, replies) -> None:
    asked = found(PASSAGE)
    replies(rewritten("off_topic"))

    _, final, _ = ask("Who won the cricket match?")

    assert final["status"] == "blocked" and asked == []


def test_a_greeting_is_answered_without_searching(ask, found, remembered: Remembered) -> None:
    asked = found(PASSAGE)

    text, final, _ = ask("hello")

    assert final["status"] == "answered" and final["citations"] == [] and text
    assert asked == [] and remembered.stored == []


# The web client always sends its own language; what the student wrote comes first.
def test_a_hindi_question_is_answered_in_hindi(ask, found, replies) -> None:
    model = replies("NOT_FOUND")

    text, _, _ = ask("हॉस्टल की फीस कितनी है?", lang="en")

    assert "Reply in: Hindi" in model.calls[-1][1].content
    assert "आधिकारिक" in text


def test_the_chosen_language_is_used_for_an_english_question(ask, found, replies) -> None:
    model = replies("You need 75% [1].")

    ask(QUESTION, lang="hi")

    assert "Reply in: Hindi" in model.calls[-1][1].content
