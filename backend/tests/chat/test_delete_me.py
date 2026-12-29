"""A student can remove everything kept about them (FR9, PR 8.3.2)."""

# ruff: noqa: F811 -- the engine fixture is imported and then named by each test
from datetime import timedelta

import pytest
from sqlalchemy import text
from test_answers_end_to_end import engine  # noqa: F401
from test_history import ME, OTHER, client_for, logged  # noqa: F401

from app.identity import users
from app.shared.public import now
from ingestion.scheduler.retention import purge_expired

ACCOUNT = "insert into users (user_id, google_sub_hash) values (:id, :id)"


@pytest.fixture(autouse=True)
def forgotten(monkeypatch) -> list:
    from app.chat import api

    dropped = []

    async def forget_many(conversation_ids: list[str]) -> None:
        dropped.extend(conversation_ids)

    monkeypatch.setattr(api, "forget_many", forget_many)
    return dropped


@pytest.fixture
async def accounts(engine) -> None:
    async with engine.begin() as connection:
        await connection.execute(text("truncate users"))
        for user in (ME, OTHER):
            await connection.execute(text(ACCOUNT), {"id": user.user_id})


async def column(engine, query: str) -> list:
    async with engine.connect() as connection:
        return list(await connection.scalars(text(query)))


async def test_everything_of_the_student_goes_and_nothing_of_another(
    engine, forgotten, accounts, monkeypatch
) -> None:
    from app.chat import api

    monkeypatch.setattr(api.pipeline, "get_engine", lambda: engine)
    assert users  # the account is removed by `identity`, through its public part
    await logged(engine, "c_1", "ans_1")
    await logged(engine, "c_2", "ans_2")
    await logged(engine, "c_3", "ans_3", user_id=OTHER.user_id)

    async with client_for(ME) as client:
        await client.post("/v1/feedback", json={"answer_id": "ans_1", "rating": 1})
        response = await client.delete("/v1/me")

    assert response.status_code == 204
    assert 'askiitj_session=""' in response.headers["set-cookie"]
    assert sorted(forgotten) == ["c_1", "c_2"]
    assert await column(engine, "select user_id from users") == [OTHER.user_id]
    words = "select distinct conversation_id from messages"
    assert await column(engine, words) == ["c_3"]
    assert await column(engine, "select feedback_id from feedback") == []


async def test_only_a_signed_in_student_can_ask_for_it(engine) -> None:
    async with client_for(None) as client:
        assert (await client.delete("/v1/me")).status_code == 401


# Feedback is kept for 2 years and messages for 180 days, so a rating may outlive its answer.
async def test_an_old_rating_whose_answer_is_gone_is_deleted_too(
    engine, forgotten, accounts, monkeypatch
) -> None:
    from app.chat import api

    monkeypatch.setattr(api.pipeline, "get_engine", lambda: engine)
    await logged(engine, "c_1", "ans_1")
    async with client_for(ME) as client:
        await client.post("/v1/feedback", json={"answer_id": "ans_1", "rating": -1})
        await purge_expired(engine, now() + timedelta(days=181))
        assert await column(engine, "select feedback_id from feedback") != []

        assert (await client.delete("/v1/me")).status_code == 204

    assert await column(engine, "select feedback_id from feedback") == []


async def test_thousands_of_conversations_are_deleted_in_time(
    engine, forgotten, accounts, monkeypatch
) -> None:
    from app.chat import api

    monkeypatch.setattr(api.pipeline, "get_engine", lambda: engine)
    many = """insert into conversations (conversation_id, user_id)
              select 'c_many_' || n, 'u_1' from generate_series(1, 3000) as n"""
    async with engine.begin() as connection:
        await connection.execute(text(many))

    async with client_for(ME) as client:
        assert (await client.delete("/v1/me")).status_code == 204

    assert len(forgotten) == 3000


# An answer still being written, or another device, must not store words after the delete.
async def test_nothing_is_stored_for_an_account_after_it_is_deleted(
    engine, forgotten, accounts, monkeypatch
) -> None:
    from app.chat import api

    monkeypatch.setattr(api.pipeline, "get_engine", lambda: engine)
    async with client_for(ME) as client:
        await client.delete("/v1/me")

    await logged(engine, "c_late", "ans_late")

    assert await column(engine, "select message_id from messages") == []
