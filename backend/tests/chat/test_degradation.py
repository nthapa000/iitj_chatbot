"""Under load the chat loses features one level at a time, never retrieval or the check (p76)."""

import pytest
from chat_fakes import PASSAGE

from app.chat import degrade, pipeline
from app.llm_gateway import budget, gateway
from app.llm_gateway.breaker import FAILED_IN_A_ROW
from app.llm_gateway.providers import FakeProvider
from app.memory.public import Turn

GOOD = "You need 75% attendance [1]."
UNCLEAR = "attendance rule?"  # short: it is rewritten at level 0
MTECH = {"program": "MTech", "mode": "regular", "joined": 202507}
STUDENTS = "What is the minimum attendance for students?"
CLARIFY = '{"standalone": "attendance rule", "intent": "rule", "needs_clarification": true}'


@pytest.fixture
def at(monkeypatch):
    def _at(level: int) -> None:
        async def forced() -> int:
            return level

        monkeypatch.setattr(degrade, "forced_level", forced)

    return _at


# The search, recording whether each call was asked to look at fewer passages.
@pytest.fixture
def narrowed(monkeypatch) -> list[bool]:
    asked: list[bool] = []

    async def find(question, cohort, narrow=False):
        asked.append(narrow)
        return [PASSAGE], None, False

    monkeypatch.setattr(pipeline, "find_passages", find)
    return asked


# The calls that were shown a passage write answers; the others rewrite the question.
def writing(provider: FakeProvider) -> list:
    return [call for call in provider.calls if "<passage" in call[-1].content]


@pytest.mark.parametrize("level,calls,fewer", [(0, 2, False), (1, 1, False), (2, 1, True)])
def test_each_level_gives_up_its_own_feature(
    ask, replies, at, narrowed, remembered, level, calls, fewer
) -> None:
    at(level)
    model = replies('{"standalone": "attendance rule?", "intent": "rule"}', GOOD)
    if calls == 1:
        model = replies(GOOD)

    _, final, _ = ask(UNCLEAR, cohort=MTECH)

    assert final["status"] == "answered", final
    assert len(model.calls) == calls and narrowed == [fewer]
    assert ("under 60 words" in writing(model)[0][-1].content) is (level >= 2)
    assert remembered.exchanges[-1].degrade_level == level


def test_level_three_asks_the_spare_model_first(ask, replies, at, narrowed, monkeypatch) -> None:
    at(3)
    main, spare = replies(GOOD), FakeProvider([GOOD])
    monkeypatch.setitem(gateway.PROVIDERS, "spare", lambda: spare)
    monkeypatch.setenv("LLM_FALLBACK_PROVIDER", "spare")
    gateway.get_settings.cache_clear()

    _, final, _ = ask(UNCLEAR, cohort=MTECH)

    assert final["status"] == "answered" and narrowed == [True]
    assert main.calls == [] and len(spare.calls) == 1


def test_level_four_asks_no_model_and_shows_the_sources(ask, replies, at, narrowed) -> None:
    at(4)
    model = replies(GOOD)

    _, final, events = ask(UNCLEAR)

    assert model.calls == [] and narrowed == [True]
    assert final["status"] == "could_not_verify" and not final["verified"]
    assert dict(events)["sources"]["items"][0]["chunk_id"] == str(PASSAGE.chunk_id)


@pytest.mark.parametrize("level", [1, 2, 3])
def test_no_level_skips_the_check_of_numbers(ask, replies, at, narrowed, level: int) -> None:
    at(level)
    replies("You need 80% attendance [1].")

    text, final, _ = ask(UNCLEAR)

    assert final["status"] == "could_not_verify" and "80" not in text


# A shorter answer from fewer passages is kept for a day that is saving, never for a normal one.
def test_an_answer_made_at_a_higher_level_is_served_only_at_such_a_level(
    ask, replies, at, index, narrowed
) -> None:
    model = replies(GOOD, GOOD)

    at(2)
    ask(STUDENTS, cohort=MTECH)
    ask(STUDENTS, cohort=MTECH)
    saved = len(model.calls)
    at(0)
    ask(STUDENTS, cohort=MTECH)

    assert (saved, len(model.calls), narrowed) == (1, 2, [True, False])


def test_a_normal_answer_is_served_at_a_higher_level_too(ask, replies, at, index, narrowed) -> None:
    model = replies(GOOD)

    at(0)
    ask(STUDENTS, cohort=MTECH)
    at(2)
    ask(STUDENTS, cohort=MTECH)

    assert len(model.calls) == 1


@pytest.mark.parametrize("level", [1, 2, 3])
def test_no_level_stops_asking_a_guest_for_their_batch(
    ask, replies, at, narrowed, level: int
) -> None:
    at(level)
    replies(CLARIFY)

    _, final, _ = ask(STUDENTS)

    assert final["status"] == "clarify" and narrowed == []


@pytest.mark.parametrize(
    "message", ["attendance kitni chahiye exam ke liye", "उपस्थिति कितनी चाहिए"]
)
def test_no_level_below_four_searches_another_language_as_typed(
    ask, replies, at, narrowed, message: str
) -> None:
    at(1)
    model = replies('{"standalone": "minimum attendance", "intent": "rule"}', GOOD)

    ask(message, cohort=MTECH)

    assert len(model.calls) == 2


def test_level_four_asks_no_model_for_a_follow_up_either(
    ask, replies, at, narrowed, remembered
) -> None:
    at(4)
    remembered.turns = [Turn("What is the fee?", "It is in the fee circular.")]
    model = replies(GOOD)

    _, final, _ = ask("and for that one?", conversation_id="c_" + "a" * 32)

    assert model.calls == [] and final["status"] == "could_not_verify"
    assert remembered.summarised == [False]


async def test_the_level_follows_the_spend_and_the_main_model(monkeypatch) -> None:
    monkeypatch.setenv("LLM_DAILY_BUDGET_USD", "1")
    monkeypatch.setenv("LLM_PROVIDER", "openai_compat")
    gateway.get_settings.cache_clear()

    levels = [await degrade.current_level()]
    budget.spent_here[budget.day_key()] = 0.8
    levels.append(await degrade.current_level())
    for _ in range(FAILED_IN_A_ROW):
        gateway.breaker_of("main", gateway.model_for("main")).record(False)
    levels.append(await degrade.current_level())
    budget.spent_here[budget.day_key()] = 1.0
    levels.append(await degrade.current_level())

    assert levels == [0, 2, 3, 4]


async def test_a_forced_level_wins_and_the_setting_is_a_floor(cache_redis, monkeypatch) -> None:
    budget.spent_here[budget.day_key()] = 9.0
    monkeypatch.setenv("LLM_PROVIDER", "openai_compat")
    monkeypatch.setenv("DEGRADE_LEVEL", "1")
    gateway.get_settings.cache_clear()

    cache_redis.stored["ops:degrade_level"] = "0"
    forced_off = await degrade.current_level()
    cache_redis.stored["ops:degrade_level"] = "nonsense"
    automatic = await degrade.current_level()
    del cache_redis.stored["ops:degrade_level"]
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    gateway.get_settings.cache_clear()
    budget.spent_here.clear()

    assert (forced_off, automatic, await degrade.current_level()) == (0, 4, 1)
