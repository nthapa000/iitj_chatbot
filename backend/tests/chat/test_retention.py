"""Old data is removed on a clock (DESIGN section 17, PR 8.3.1)."""

# ruff: noqa: F811 -- the engine fixture is imported and then named by each test
from datetime import timedelta

from sqlalchemy import text
from test_answers_end_to_end import engine  # noqa: F401
from test_history import ME, client_for, forgotten, logged  # noqa: F401

from app.shared.public import now
from ingestion.scheduler.retention import purge_expired


async def counts(engine) -> dict[str, int]:
    tables = ("messages", "citations", "conversations", "feedback", "audit_log")
    async with engine.connect() as connection:
        return {
            table: await connection.scalar(text(f"select count(*) from {table}"))
            for table in tables
        }


async def test_each_kind_of_data_goes_when_its_time_is_over(engine, forgotten) -> None:
    async with engine.begin() as connection:
        await connection.execute(text("truncate audit_log"))
        add = "insert into audit_log (actor, action, target) values ('me', 'retire', 'doc')"
        await connection.execute(text(add))
    await logged(engine, "c_1", "ans_1")
    async with client_for(ME) as client:
        await client.post("/v1/feedback", json={"answer_id": "ans_1", "rating": -1})

    await purge_expired(engine, now() + timedelta(days=179))
    assert await counts(engine) == {
        "messages": 2, "citations": 1, "conversations": 1, "feedback": 1, "audit_log": 1
    }  # fmt: skip

    await purge_expired(engine, now() + timedelta(days=181))
    assert await counts(engine) == {
        "messages": 0, "citations": 0, "conversations": 0, "feedback": 1, "audit_log": 1
    }  # fmt: skip

    await purge_expired(engine, now() + timedelta(days=731))
    assert (await counts(engine))["feedback"] == 0
    assert (await counts(engine))["audit_log"] == 1

    removed = await purge_expired(engine, now() + timedelta(days=1096))
    assert removed["audit_log"] == 1
