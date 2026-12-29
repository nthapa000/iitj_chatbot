"""A checked answer is given again only to the same question of the same kind of student."""

import pytest
from chat_fakes import PASSAGE

from app.chat import cached
from app.memory.public import Turn
from app.retrieval.public import Cohort

GOOD = "You need 75% attendance [1]."
QUESTION = "What is the minimum attendance for students?"
MTECH = {"program": "MTech", "mode": "regular", "joined": 202507}


# A student whose batch is known asks a clear first question: no model is needed to rewrite it.
def asked(ask, message: str = QUESTION, **body) -> tuple[str, dict, list]:
    return ask(message, **({"cohort": MTECH} | body))


# The answers kept, apart from the search results, which hold only passage ids.
def answers(redis) -> list[str]:
    return [key for key in redis.stored if key.startswith("cache:exact:")]


def test_the_same_question_again_asks_no_model(ask, replies, index, remembered) -> None:
    model = replies(GOOD)

    first_text, first, _ = asked(ask)
    text, final, events = asked(ask, "what is the minimum attendance for students")

    assert len(model.calls) == 1 and text == first_text
    assert final["citations"] == first["citations"] and final["verified"] is True
    assert dict(events)["sources"]["items"][0]["chunk_id"] == str(PASSAGE.chunk_id)
    assert final["answer_id"] != first["answer_id"]
    assert [exchange.cache for exchange in remembered.exchanges] == [None, "exact"]
    assert remembered.exchanges[1].cost_usd == 0 and remembered.exchanges[1].tokens == {}


@pytest.mark.parametrize(
    "other", [{"cohort": MTECH | {"program": "PhD"}}, {"cohort": MTECH | {"joined": 202407}}]
)
def test_two_cohorts_never_share_an_answer(ask, replies, index, other: dict) -> None:
    model = replies(GOOD, GOOD)

    asked(ask, cohort=MTECH)
    asked(ask, **other)

    assert len(model.calls) == 2


def test_another_reply_language_is_another_answer(ask, replies, index) -> None:
    model = replies(GOOD, GOOD)

    asked(ask, lang="en")
    asked(ask, lang="hi")

    assert len(model.calls) == 2


def test_a_change_of_the_index_is_a_miss(ask, replies, index) -> None:
    model = replies(GOOD, GOOD)

    asked(ask)
    index.state = "v1.2"
    asked(ask)

    assert len(model.calls) == 2


def test_an_answer_whose_passage_was_retired_is_not_given_again(ask, replies, index) -> None:
    model = replies(GOOD, GOOD)

    asked(ask)
    index.gone = True
    asked(ask)

    assert len(model.calls) == 2


def test_an_answer_that_failed_the_check_is_not_kept(ask, replies, index, cache_redis) -> None:
    replies("You need 80% attendance [1].", "You need 80% attendance [1].")

    _, final, _ = asked(ask)

    assert final["status"] == "could_not_verify" and answers(cache_redis) == []


def test_a_question_with_the_students_own_numbers_is_not_kept(
    ask, replies, index, cache_redis
) -> None:
    replies(GOOD)

    asked(ask, "I have 60% attendance, is 75% needed?")

    assert answers(cache_redis) == []


def test_a_masked_number_keeps_the_question_out_of_the_cache(
    ask, replies, index, cache_redis
) -> None:
    replies("not json", GOOD)

    asked(ask, "what attendance is needed for m25csa999")

    assert answers(cache_redis) == []


def test_a_follow_up_is_neither_kept_nor_served_from_the_cache(
    ask, replies, index, remembered, cache_redis
) -> None:
    remembered.turns = [Turn("What is the fee?", "It is in the fee circular.")]
    replies("not json", "not json", GOOD)

    asked(ask, "and attendance?", conversation_id="c_" + "a" * 32)

    assert answers(cache_redis) == []


def test_without_an_index_state_nothing_is_cached(ask, replies, index, cache_redis) -> None:
    index.state = None
    model = replies(GOOD, GOOD)

    asked(ask)
    asked(ask)

    assert len(model.calls) == 2 and answers(cache_redis) == []


def test_a_near_question_is_answered_by_meaning_when_switched_on(
    ask, replies, index, monkeypatch
) -> None:
    saved: list = []

    async def save(engine, key, vector, payload, *, scope, entities):
        saved.append((scope, entities, payload))

    async def find(engine, vector, threshold, *, scope, entities):
        same = [p for s, e, p in saved if (s, e) == (scope, entities)]
        return same[0] if same else None

    monkeypatch.setenv("SEMCACHE_ENABLED", "true")
    monkeypatch.setattr(cached, "save_similar", save)
    monkeypatch.setattr(cached, "find_similar", find)
    model = replies(GOOD, GOOD)

    asked(ask, "How much attendance is needed by students?")
    asked(ask, "what is the attendance needed by students")
    asked(ask, "How much attendance is not needed by students?")

    assert len(model.calls) == 2


async def test_found_passages_are_searched_once_until_the_index_changes(monkeypatch, index):
    searched: list = []

    async def find(question, cohort):
        searched.append(question)
        return [PASSAGE], None, False

    async def rules(engine, cohort):
        return None

    monkeypatch.setattr(cached, "rules_for", rules)

    for state in ("v1.1", "v1.1", "v1.2"):
        index.state = state
        passages, _, _ = await cached.passages_for(None, "attendance", Cohort(), find)
        assert passages == [PASSAGE]

    assert len(searched) == 2
