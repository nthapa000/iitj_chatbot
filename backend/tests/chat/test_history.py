"""A student's conversations: listing, reading, deleting, feedback and sources (PR 6.2)."""

# ruff: noqa: F811 -- the engine fixture is imported and then named by each test
import asyncio
import json
from uuid import uuid4

import pytest
from chat_fakes import Remembered
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from test_answers_end_to_end import engine, index_one_passage  # noqa: F401

from app.chat import api, history, pipeline
from app.chat import log as message_log
from app.chat.log import Exchange
from app.identity.session import COOKIE
from app.identity.tokens import User, session_token
from app.main import create_app

ME, OTHER = User("u_1"), User("u_2")


# The folder's fixture also stands in for the log; here the log is the thing under test.
@pytest.fixture
def remembered(monkeypatch) -> Remembered:
    memory = Remembered()
    for name in ("load", "append", "keep_summary"):
        monkeypatch.setattr(pipeline, name, getattr(memory, name))
    return memory


def client_for(user: User | None) -> AsyncClient:
    cookies = {COOKIE: session_token(user)} if user else None
    transport = ASGITransport(app=create_app(), raise_app_exceptions=False)
    return AsyncClient(transport=transport, base_url="http://test", cookies=cookies)


@pytest.fixture(autouse=True)
def forgotten(monkeypatch) -> list:
    dropped = []

    async def forget(conversation_id: str) -> None:
        dropped.append(conversation_id)

    monkeypatch.setattr(api, "forget", forget)
    return dropped


async def logged(engine, conversation: str, answer_id: str, user_id: str | None = "u_1", **more):
    given = {"question": f"question of {answer_id}", "answer": "an answer [1].", "cited": True}
    given |= more
    passages = [(1, str(uuid4()), given["cited"])]
    exchange = Exchange(
        conversation, answer_id, given["question"], "q", given["answer"], "rules", "en",
        "answered", {}, passages, verified=True, user_id=user_id,
    )  # fmt: skip
    await message_log.write(engine, exchange)


async def test_only_my_conversations_are_listed_newest_first(engine) -> None:
    for number in (1, 2, 3):
        await logged(engine, f"c_{number}", f"ans_{number}")
    await logged(engine, "c_other", "ans_other", "u_2")
    await logged(engine, "c_guest", "ans_guest", None)

    async with client_for(ME) as client:
        first = (await client.get("/v1/conversations?limit=2")).json()
        rest = (await client.get(f"/v1/conversations?limit=2&cursor={first['next_cursor']}")).json()

    listed = [item["conversation_id"] for item in first["items"] + rest["items"]]
    assert listed == ["c_3", "c_2", "c_1"] and rest["next_cursor"] is None
    assert first["items"][0]["title"] == "question of ans_3"


async def test_a_conversation_is_read_with_its_messages_and_citations(engine) -> None:
    await logged(engine, "c_1", "ans_1")
    await logged(engine, "c_1", "ans_2")

    async with client_for(ME) as client:
        read = (await client.get("/v1/conversations/c_1")).json()

    said = [(message["role"], message["message_id"]) for message in read["messages"]]
    expected = [("user", "ans_1_q"), ("assistant", "ans_1"), ("user", "ans_2_q")]
    assert said == [*expected, ("assistant", "ans_2")]
    answer = read["messages"][1]
    assert answer["verified"] is True and answer["citations"][0]["cited"] is True


@pytest.mark.parametrize("path", ["/v1/conversations/c_1", "/v1/conversations/c_nobody"])
async def test_another_students_conversation_is_not_found(engine, path: str) -> None:
    await logged(engine, "c_1", "ans_1")

    async with client_for(OTHER) as client:
        read, removed = await client.get(path), await client.delete(path)

    assert (read.status_code, removed.status_code) == (404, 404)
    assert await message_log.recent_turns(engine, "c_1")


async def test_history_needs_a_signed_in_student(engine) -> None:
    async with client_for(None) as client:
        for path in ("/v1/conversations", "/v1/conversations/c_1"):
            assert (await client.get(path)).status_code == 401
        assert (await client.delete("/v1/conversations/c_1")).status_code == 401


async def test_delete_removes_the_words_and_keeps_the_id_closed(engine, forgotten) -> None:
    await logged(engine, "c_" + "a" * 32, "ans_1")
    conversation = "c_" + "a" * 32

    async with client_for(ME) as client:
        await client.post("/v1/feedback", json={"answer_id": "ans_1", "rating": -1})
        removed = await client.delete(f"/v1/conversations/{conversation}")
        listed = (await client.get("/v1/conversations")).json()["items"]
        read = await client.get(f"/v1/conversations/{conversation}")
        again = await client.post(
            "/v1/chat", json={"message": "hi", "conversation_id": conversation}
        )

    assert (removed.status_code, listed, read.status_code) == (204, [], 404)
    assert again.status_code == 404 and forgotten == [conversation]
    async with engine.connect() as connection:
        left = await connection.scalar(
            text(
                "select (select count(*) from messages) + (select count(*) from citations)"
                " + (select count(*) from feedback)"
            )
        )
    assert left == 0


# An answer still being written when its conversation is deleted must not bring it back.
async def test_a_late_write_adds_nothing_to_a_deleted_conversation(engine) -> None:
    await logged(engine, "c_1", "ans_1")
    async with client_for(ME) as client:
        await client.delete("/v1/conversations/c_1")

    await logged(engine, "c_1", "ans_2")

    async with engine.connect() as connection:
        assert await connection.scalar(text("select count(*) from messages")) == 0


async def test_feedback_on_my_answer_is_kept_once_with_its_comment_masked(engine) -> None:
    await logged(engine, "c_1", "ans_1")
    body = {"answer_id": "ans_1", "rating": -1, "reason": "wrong"}
    stored = text("select message_id, rating, comment, review_status from feedback")

    async with client_for(ME) as client:
        first = await client.post("/v1/feedback", json=body | {"comment": "I am b22cs999"})
        async with engine.connect() as connection:
            (row,) = (await connection.execute(stored)).all()
        second = await client.post("/v1/feedback", json={"answer_id": "ans_1", "rating": 1})

    assert (first.status_code, second.status_code) == (204, 204)
    assert "b22cs999" not in row.comment and row.review_status == "open"
    async with engine.connect() as connection:
        (changed,) = (await connection.execute(stored)).all()
    assert (changed.rating, changed.review_status) == (1, None)


@pytest.mark.parametrize("answer_id", ["ans_1", "ans_1_q", "ans_none"])
async def test_feedback_is_only_for_my_own_answers(engine, answer_id: str) -> None:
    await logged(engine, "c_1", "ans_1")
    user = OTHER if answer_id == "ans_1" else ME

    async with client_for(user) as client:
        refused = await client.post("/v1/feedback", json={"answer_id": answer_id, "rating": 1})

    assert refused.status_code == 404


async def test_feedback_is_checked_and_needs_a_student(engine) -> None:
    async with client_for(ME) as client:
        bad = await client.post("/v1/feedback", json={"answer_id": "ans_1", "rating": 0})
    async with client_for(None) as client:
        guest = await client.post("/v1/feedback", json={"answer_id": "ans_1", "rating": 1})

    assert (bad.status_code, guest.status_code) == (422, 401)


async def test_a_source_gives_the_passage_and_the_official_page(engine) -> None:
    await index_one_passage(engine)
    async with engine.connect() as connection:
        chunk_id = await connection.scalar(text("select chunk_id from chunks"))

    async with client_for(None) as client:
        source = (await client.get(f"/v1/sources/{chunk_id}")).json()
        async with engine.begin() as connection:
            await connection.execute(text("update document_versions set status = 'retired'"))
        retired = await client.get(f"/v1/sources/{chunk_id}")
        unknown = await client.get(f"/v1/sources/{uuid4()}")
        nonsense = await client.get("/v1/sources/nonsense")

    assert source["official_url"].endswith("/hostel") and source["page"] == 1
    assert "laundry" in source["text"] and source["file_url"] is None, json.dumps(source)
    assert (retired.status_code, unknown.status_code, nonsense.status_code) == (404, 404, 422)


# A thumb sent while the conversation is being deleted must not leave its comment behind.
async def test_feedback_waits_for_a_delete_in_progress(engine) -> None:
    await logged(engine, "c_1", "ans_1")
    given = history.Feedback("ans_1", -1, comment="my words")

    async with engine.begin() as deleting:
        owned = {"id": "c_1", "user_id": "u_1"}
        await deleting.execute(text(history.CLOSE), owned)
        for statement in history.ERASE:
            await deleting.execute(text(statement), {"id": "c_1"})
        rating = asyncio.create_task(history.keep_feedback(engine, "u_1", given))
        await asyncio.sleep(0.3)  # long enough for it to reach the locked row

    assert await rating is False
    async with engine.connect() as connection:
        assert await connection.scalar(text("select count(*) from feedback")) == 0


# The migration creates the months ahead, so that rows do not pile up in the default partition.
async def test_messages_of_a_coming_month_have_their_own_partition(engine) -> None:
    await logged(engine, "c_1", "ans_1")
    moved = text("update messages set created_at = '2027-01-15' returning tableoid::regclass::text")

    async with engine.begin() as connection:
        tables = set((await connection.execute(moved)).scalars())

    assert tables == {"messages_y2027m01"}
