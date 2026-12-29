"""A student can remove everything kept about them (FR9, PR 8.3.2)."""

# ruff: noqa: F811 -- the engine fixture is imported and then named by each test
import pytest
from sqlalchemy import text
from test_answers_end_to_end import engine  # noqa: F401
from test_history import ME, OTHER, client_for, forgotten, logged  # noqa: F401

from app.identity import users

ACCOUNT = "insert into users (user_id, google_sub_hash) values (:id, :id)"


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
