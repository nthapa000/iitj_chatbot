"""The users table: one row per Google account, without its address (PR 6.1.3)."""

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.identity import users


@pytest.fixture
async def engine(migrated_database_url: str) -> AsyncEngine:
    engine = create_async_engine(migrated_database_url)
    async with engine.begin() as connection:
        await connection.execute(text("truncate users"))
    yield engine
    await engine.dispose()


async def test_one_google_account_is_one_user(engine) -> None:
    first = await users.sign_in(engine, "1122")
    again = await users.sign_in(engine, "1122")
    other = await users.sign_in(engine, "3344")

    assert first.user.user_id == again.user.user_id != other.user.user_id
    assert first.user.user_id.startswith("u_") and not first.consented
    async with engine.connect() as connection:
        stored = (await connection.execute(text("select * from users"))).mappings().all()
    assert len(stored) == 2 and "1122" not in str(stored)


async def test_the_profile_is_kept_with_when_consent_was_given(engine) -> None:
    user_id = (await users.sign_in(engine, "1122")).user.user_id
    stamp = text("select consent_at, cohort_source from users where user_id = :id")

    await users.set_profile(engine, user_id, "MTech", "regular", 202507)
    async with engine.connect() as connection:
        first = (await connection.execute(stamp, {"id": user_id})).one()
    changed = await users.set_profile(engine, user_id, "PhD", "regular", 202301)
    async with engine.connect() as connection:
        second = (await connection.execute(stamp, {"id": user_id})).one()

    assert (changed.user.program, changed.user.joined, changed.consented) == ("PhD", 202301, True)
    assert first.consent_at == second.consent_at and second.cohort_source == "self"


async def test_an_unknown_user_has_no_account(engine) -> None:
    assert await users.find(engine, "u_nobody") is None
