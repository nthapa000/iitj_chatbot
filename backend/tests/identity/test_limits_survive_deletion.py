"""Deleting an account and signing in again must not give a fresh day's allowance (PR 8.3)."""

from sqlalchemy import text

from app.identity.limits import caller
from app.identity.public import delete_account
from app.identity.tokens import session_token, user_of
from app.identity.users import sign_in


async def test_a_new_account_of_the_same_google_id_is_counted_as_the_old_one(
    migrated_database_url,
) -> None:
    from sqlalchemy.ext.asyncio import create_async_engine

    engine = create_async_engine(migrated_database_url)
    async with engine.begin() as connection:
        await connection.execute(text("truncate users"))
    first = (await sign_in(engine, "google-id-1")).user
    await delete_account(engine, first.user_id)
    second = (await sign_in(engine, "google-id-1")).user
    await engine.dispose()

    assert second.user_id != first.user_id
    # What the limits count by also travels in the session cookie.
    assert caller(user_of(session_token(second)), None) == caller(first, None)
