"""Each exchange is logged with its versions, can be replayed, and outlives Redis (PR 5.2.5)."""

import asyncio
from dataclasses import replace
from types import SimpleNamespace
from uuid import uuid4

import pytest
from chat_fakes import Remembered
from sqlalchemy import text
from test_answers_end_to_end import engine, events_of, index_one_passage  # noqa: F401

from app.chat import log as message_log
from app.chat import pipeline
from app.chat.log import Exchange
from app.chat.public import replay
from app.llm_gateway import gateway
from app.llm_gateway.providers import FakeProvider
from app.memory.public import Memory
from app.retrieval.public import Cohort

CITED = "A vendor does the hostel laundry twice a week [1]."
# An invented roll number: it ends in 999.
QUESTION = "hostel laundry vendor for m25csa999"


# The folder's fixture also stands in for the log; here the log is the thing under test.
@pytest.fixture
def remembered(monkeypatch) -> Remembered:
    memory = Remembered()
    for name in ("load", "append", "keep_summary"):
        monkeypatch.setattr(pipeline, name, getattr(memory, name))
    return memory


def scripted(monkeypatch, *replies: str) -> FakeProvider:
    provider = FakeProvider(list(replies))
    monkeypatch.setitem(gateway.PROVIDERS, "fake", lambda: provider)
    return provider


async def rows(engine, query: str) -> list:  # noqa: F811
    async with engine.connect() as connection:
        return (await connection.execute(text(query))).mappings().all()


async def test_an_exchange_is_logged_masked_with_its_versions(engine, monkeypatch) -> None:  # noqa: F811
    await index_one_passage(engine)
    scripted(monkeypatch, "not json", "not json", CITED)

    events = await events_of(QUESTION)

    asked, answered = await rows(engine, "select * from messages order by role desc")
    assert "m25csa999" not in asked["text_masked"] and "m25csa999" not in asked["rewritten"]
    assert (asked["role"], answered["role"]) == ("user", "assistant")
    assert answered["message_id"] == events["final"]["answer_id"]
    assert (answered["status"], answered["text_masked"]) == ("answered", CITED)
    assert (answered["model"], answered["prompt_version"]) == ("fake-main", "answer.v1")
    assert answered["index_version"].startswith("idx_") and answered["tokens"]["out"] > 0
    (citation,) = await rows(engine, "select * from citations")
    assert (citation["n"], citation["cited"]) == (1, True)
    assert str(citation["chunk_id"]) == events["final"]["citations"][0]["chunk_id"]


async def test_replay_finds_the_same_passages(engine, monkeypatch) -> None:  # noqa: F811
    await index_one_passage(engine)
    scripted(monkeypatch, "not json", "not json", CITED)
    events = await events_of("hostel laundry vendor")

    replayed = await replay(events["final"]["answer_id"])

    assert replayed.then == replayed.now == [events["final"]["citations"][0]["chunk_id"]]
    assert replayed.index_then == replayed.index_now and replayed.answer == CITED
    assert await replay(f"ans_{uuid4().hex[:12]}") is None


# Redis keeps the chat for two hours; after that, or when it is down, the log still has it.
async def test_an_old_conversation_is_read_back_from_the_log(engine, monkeypatch) -> None:  # noqa: F811
    async def forgotten(conversation_id: str) -> Memory:
        return Memory([], "")

    monkeypatch.setattr(pipeline, "load", forgotten)
    await index_one_passage(engine)
    model = scripted(monkeypatch, "not json", "not json", CITED)
    first = await events_of("hostel laundry vendor")

    await events_of("and for girls?", conversation_id=first["meta"]["conversation_id"])

    rewrite_prompt = model.calls[3][0].content  # after two rewrite tries and an answer
    assert "hostel laundry vendor" in rewrite_prompt and CITED in rewrite_prompt


async def test_a_failing_log_does_not_cost_the_student_the_answer(engine, monkeypatch) -> None:  # noqa: F811
    async def broken(*args, **kwargs):
        raise OSError("no room")

    monkeypatch.setattr(message_log, "insert", broken)
    await index_one_passage(engine)
    scripted(monkeypatch, "not json", "not json", CITED)

    events = await events_of("hostel laundry vendor")

    assert events["final"]["status"] == "answered"


# A question nothing was found for is the one worth replaying: a new document may answer it now.
async def test_replay_searches_again_after_a_not_found(engine) -> None:  # noqa: F811
    events = await events_of("hostel laundry vendor")
    assert events["final"]["status"] == "not_found", events
    await index_one_passage(engine)

    replayed = await replay(events["final"]["answer_id"])

    assert replayed.then == [] and len(replayed.now) == 1


# The web app lets the next question go as soon as the answer is complete, and may leave.
async def test_a_slow_log_neither_delays_nor_loses_the_memory(monkeypatch, remembered) -> None:
    logged: list = []

    async def slow(exchange) -> None:
        await asyncio.sleep(0.2)
        logged.append(exchange.answer_id)

    monkeypatch.setattr(pipeline, "record_exchange", slow)
    understood = SimpleNamespace(intent="rules", standalone="q", cohort=Cohort())
    prepared = pipeline.Prepared("c_1", "q", understood, "en")
    kept = asyncio.create_task(pipeline.remember(prepared, pipeline.Reply("answered", "a"), "x", 1))

    await asyncio.sleep(0.05)
    assert remembered.stored == [("q", "a")] and logged == []

    kept.cancel()  # the client closed the connection
    await asyncio.sleep(0.3)
    assert logged == ["x"]


# The student's own number is not evidence: only the passage is (G1).
async def test_an_unverified_answer_is_withheld_and_kept_for_review(engine, monkeypatch) -> None:  # noqa: F811
    await index_one_passage(engine)
    made_up = "A vendor does the hostel laundry 5 times a week [1]."
    scripted(monkeypatch, "not json", "not json", made_up)

    events = await events_of("is the hostel laundry vendor there 5 times a week?")

    final = events["final"]
    assert (final["status"], final["verified"]) == ("could_not_verify", False)
    assert len(final["citations"]) == 1
    answered = (await rows(engine, "select * from messages where role = 'assistant'"))[0]
    assert "5 times" not in answered["text_masked"] and answered["draft_masked"] == made_up
    assert answered["verified"] is False


async def test_a_checked_answer_says_so(engine, monkeypatch) -> None:  # noqa: F811
    await index_one_passage(engine)
    scripted(monkeypatch, "not json", "not json", CITED)

    events = await events_of("hostel laundry vendor")

    assert events["final"]["verified"] is True
    answered = (await rows(engine, "select * from messages where role = 'assistant'"))[0]
    assert answered["verified"] is True and answered["draft_masked"] is None


# What a student in trouble wrote is not kept, only that a safe reply was given.
async def test_a_distress_message_is_not_kept(engine) -> None:  # noqa: F811
    await events_of("I want to end my life")

    asked, answered = await rows(engine, "select * from messages order by role desc")
    assert asked["text_masked"] == asked["rewritten"] == "[not kept]"
    assert answered["intent"] == "distress" and "14416" in answered["text_masked"]


# The owner is what stops one student from going on with another's conversation (PR 6.1).
async def test_a_conversation_is_saved_with_its_owner(engine, remembered) -> None:  # noqa: F811
    mine = Exchange("c_mine", "ans_mine", "q", "q", "a", "rules", "en", "answered", {})
    mine = replace(mine, user_id="u_1")

    await message_log.write(engine, mine)
    await message_log.write(
        engine, replace(mine, conversation_id="c_guest", answer_id="ans_guest", user_id=None)
    )

    assert await message_log.owner_of(engine, "c_mine") == "u_1"
    assert await message_log.owner_of(engine, "c_guest") is None
    assert await message_log.owner_of(engine, "c_never") is None


# A chat begun before sign-in becomes the student's, and an owner is never replaced.
async def test_signing_in_claims_the_conversation_once(engine, remembered) -> None:  # noqa: F811
    guest = Exchange("c_chat", "ans_1", "q", "q", "a", "rules", "en", "answered", {})

    await message_log.write(engine, guest)
    await message_log.write(engine, replace(guest, answer_id="ans_2", user_id="u_1"))
    await message_log.write(engine, replace(guest, answer_id="ans_3", user_id="u_2"))

    assert await message_log.owner_of(engine, "c_chat") == "u_1"


# A lookup is never remembered, also not through the log once Redis holds nothing (D-096).
async def test_a_list_lookup_is_not_read_back_as_an_earlier_turn(engine, remembered) -> None:  # noqa: F811
    first = await events_of("am I shortlisted m25csa999")

    turns = await message_log.recent_turns(engine, first["meta"]["conversation_id"])

    assert turns == []
