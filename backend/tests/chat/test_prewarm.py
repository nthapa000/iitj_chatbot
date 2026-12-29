"""Questions asked ahead of a deadline are answered from the cache for the students after (p59)."""

from datetime import date

import pytest

from app.chat import suggestions
from app.chat.public import warm_up
from app.retrieval.public import Cohort
from scripts import prewarm

GOOD = "You need 75% attendance [1]."
QUESTION = "What is the minimum attendance for students?"
MTECH = Cohort("MTech", "regular", 202507)


async def test_a_warmed_question_asks_no_model_again(ask, replies, index) -> None:
    model = replies(GOOD)

    first = await warm_up(QUESTION, "en", MTECH)
    again = await warm_up(QUESTION, "en", MTECH)
    asked = ask(QUESTION, cohort={"program": "MTech", "mode": "regular", "joined": 202507})[1]

    assert (first, again) == ("kept", "already kept")
    assert asked["status"] == "answered" and len(model.calls) == 1


async def test_an_answer_that_is_not_kept_says_why(replies, index) -> None:
    replies("You need 80% attendance [1].")

    assert await warm_up(QUESTION, "en", MTECH) == "not kept: could_not_verify"


def test_every_question_of_the_season_is_warmed_not_only_those_shown(monkeypatch) -> None:
    monkeypatch.setattr(suggestions, "today", lambda: date(2026, 11, 15))

    questions = suggestions.all_questions("en")

    assert len(questions) > suggestions.MOST
    assert suggestions.suggest("en") == questions[: suggestions.MOST]


def test_a_run_that_would_call_hosted_models_needs_a_yes(monkeypatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "openai_compat")

    with pytest.raises(SystemExit, match="pass paid=1"):
        prewarm.main(["--cohort", "MTech,regular,202507"])


def test_a_mistyped_cohort_stops_the_run() -> None:
    with pytest.raises(SystemExit):
        prewarm.main(["--cohort", "MTec,regular,202507"])
