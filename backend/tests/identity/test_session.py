"""Our session token and its cookie: who is asking, for 30 minutes (PR 6.1.2)."""

import jwt
import pytest

from app.identity.public import User
from app.identity.tokens import issue, read, session_token, user_of
from app.shared.public import AppError, ErrorCode

USER = User("u_1", "student", "MTech", "regular", 202507)


def test_the_token_carries_the_user_and_the_cohort() -> None:
    assert user_of(session_token(USER)) == USER


@pytest.mark.parametrize(
    "token",
    [
        lambda: session_token(USER)[:-2] + "xx",
        lambda: jwt.encode({"sub": "u_1", "aud": "session"}, "someone else's key" * 3, "HS256"),
        lambda: jwt.encode({"sub": "u_1", "aud": "session"}, "", "none"),
        lambda: issue({"sub": "u_1"}, "login", 10),  # a sign-in state is not a session
        lambda: issue({"sub": "u_1"}, "session", -1),  # expired
    ],
)
def test_a_token_we_did_not_issue_as_a_session_is_refused(token) -> None:
    with pytest.raises(AppError) as refused:
        user_of(token())

    assert refused.value.code == ErrorCode.UNAUTHENTICATED


def test_a_token_of_one_kind_is_not_read_as_another() -> None:
    assert read(session_token(USER), "login") is None
