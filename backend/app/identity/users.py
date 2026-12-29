"""The `users` table: who has signed in, the cohort they picked and when they consented."""

import asyncio
import hashlib
import logging
import secrets
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from app.identity.tokens import User
from app.shared.public import AppError, ErrorCode

TIMEOUT_SECONDS = 3.0
COLUMNS = "user_id, role, program, mode, joined, consent_at, google_sub_hash"
# The update changes nothing; it makes the existing row come back.
SIGN_IN = f"""
    insert into users (user_id, google_sub_hash) values (:user_id, :sub_hash)
    on conflict (google_sub_hash) do update set google_sub_hash = excluded.google_sub_hash
    returning {COLUMNS}
"""
SET_PROFILE = f"""
    update users set program = :program, mode = :mode, joined = :joined, cohort_source = 'self',
                     consent_at = coalesce(consent_at, now())
    where user_id = :user_id
    returning {COLUMNS}
"""
FIND = f"select {COLUMNS} from users where user_id = :user_id"

REMOVE = f"delete from users where user_id = :user_id returning {COLUMNS}"

log = logging.getLogger("askiitj.identity")


@dataclass(frozen=True)
class Account:
    user: User
    consented: bool


# One statement in its own transaction; None when it names no row.
async def run(engine: AsyncEngine, statement: str, values: dict) -> Account | None:
    try:
        async with asyncio.timeout(TIMEOUT_SECONDS), engine.begin() as connection:
            row = (await connection.execute(text(statement), values)).mappings().first()
    except (SQLAlchemyError, OSError) as error:
        log.error("users unreachable", extra={"error_type": type(error).__name__})
        message = "Your profile cannot be reached just now. Please try again in a moment."
        raise AppError(ErrorCode.UPSTREAM_UNAVAILABLE, message) from error
    if row is None:
        return None
    # A hash of Google's id, not the account's own id: deleting an account gives no new limits.
    counted_as = row["google_sub_hash"][:32]
    cohort = (row["program"], row["mode"], row["joined"])
    user = User(row["user_id"], row["role"], *cohort, counted_as)
    return Account(user, row["consent_at"] is not None)


# The account of a Google id, made at the first sign-in.
async def sign_in(engine: AsyncEngine, google_sub: str) -> Account:
    sub_hash = hashlib.sha256(google_sub.encode()).hexdigest()
    values = {"user_id": f"u_{secrets.token_urlsafe(18)}", "sub_hash": sub_hash}
    return await run(engine, SIGN_IN, values)


async def find(engine: AsyncEngine, user_id: str) -> Account | None:
    return await run(engine, FIND, {"user_id": user_id})


async def set_profile(
    engine: AsyncEngine, user_id: str, program: str, mode: str, joined: int
) -> Account | None:
    values = {"user_id": user_id, "program": program, "mode": mode, "joined": joined}
    return await run(engine, SET_PROFILE, values)


# Remove the account: the row holds no name or email, only the batch and the consent time.
async def delete(engine: AsyncEngine, user_id: str) -> None:
    await run(engine, REMOVE, {"user_id": user_id})
