"""One question answered for the eval suite: the real pipeline, nothing stored (PR 5.4)."""

from chat_fakes import PASSAGE

from app.chat import pipeline
from app.chat.public import answer_once
from app.llm_gateway import gateway
from app.llm_gateway.providers import DownProvider
from app.retrieval.public import Cohort


async def test_it_returns_what_the_student_would_see_and_stores_nothing(
    found, replies, remembered
) -> None:
    replies("You need 75% [1].")

    answered = await answer_once(
        "What is the minimum attendance?", [], Cohort("MTech", joined=202507)
    )

    assert (answered.status, answered.text, answered.verified) == (
        "answered",
        "You need 75% [1].",
        True,
    )
    assert answered.cited == [1] and PASSAGE.text in answered.passages[0]
    assert "2023-02-20" in answered.dated and "joined July 2025" in "\n".join(answered.dated)
    assert remembered.stored == []


async def test_a_follow_up_is_read_with_the_turns_given(found, replies) -> None:
    model = replies("not json", "not json", "You need 75% [1].")

    await answer_once("and for PhD?", [("minimum attendance?", "75% [1].")], Cohort())

    assert "minimum attendance?" in model.calls[0][0].content


# The eval must know when no model wrote and when the search ran without one of its parts.
async def test_an_outage_and_a_degraded_search_are_told(found, monkeypatch) -> None:
    async def keyword_only(question, cohort):
        return [PASSAGE], None, True

    monkeypatch.setattr(pipeline, "find_passages", keyword_only)
    monkeypatch.setattr(gateway, "PROVIDERS", {**gateway.PROVIDERS, "fake": DownProvider})

    answered = await answer_once("What is the minimum attendance?", [], Cohort())

    assert (answered.status, answered.outage, answered.degraded) == ("could_not_verify", True, True)
