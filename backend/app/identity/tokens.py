"""The tokens this API signs: the session of a signed-in student and the state of a sign-in.

Signed with JWT_SECRET (HS256). Each kind has its own audience, so one is never read as the other.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt

from app.config import Settings
from app.shared.public import AppError, ErrorCode

ALGORITHM = "HS256"
SESSION = "session"


@dataclass(frozen=True)
class User:
    """A signed-in student and the cohort their profile says; None where it was never picked."""

    user_id: str
    role: str = "student"
    program: str | None = None
    mode: str | None = None
    joined: int | None = None  # YYYYMM
    counted_as: str = ""  # what the limits count by; the same after a new account


# A token of one kind that stops counting after `minutes`.
def issue(claims: dict, kind: str, minutes: int) -> str:
    now = datetime.now(UTC)
    body = claims | {"aud": kind, "iat": now, "exp": now + timedelta(minutes=minutes)}
    return jwt.encode(body, Settings().jwt_secret.get_secret_value(), ALGORITHM)


# The claims of a token of this kind, or None when it is not one of ours or has run out.
def read(token: str, kind: str) -> dict | None:
    secret = Settings().jwt_secret.get_secret_value()
    try:
        return jwt.decode(token, secret, [ALGORITHM], audience=kind, options={"require": ["exp"]})
    except jwt.InvalidTokenError:
        return None


def session_token(user: User) -> str:
    claims = {"sub": user.user_id, "role": user.role, "program": user.program}
    claims |= {"mode": user.mode, "joined": user.joined, "counted": user.counted_as}
    return issue(claims, SESSION, Settings().jwt_ttl_minutes)


# Who a session token stands for; 401 for any other token.
def user_of(token: str) -> User:
    claims = read(token, SESSION)
    if claims is None:
        raise AppError(ErrorCode.UNAUTHENTICATED, "Please sign in again.")
    return User(
        claims["sub"],
        claims.get("role", "student"),
        claims.get("program"),
        claims.get("mode"),
        claims.get("joined"),
        claims.get("counted", ""),
    )
