"""Signing in and out, and the profile, over HTTP (PR 6.1)."""

from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

from app.identity import google, routes, users
from app.identity.session import COOKIE
from app.identity.tokens import User, session_token, user_of
from app.identity.users import Account
from app.main import create_app
from app.shared.public import AppError, ErrorCode


@pytest.fixture
def client(monkeypatch) -> TestClient:
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "client-1")
    monkeypatch.setattr(routes, "get_engine", lambda: None)
    return TestClient(create_app(), raise_server_exceptions=False, follow_redirects=False)


# Stands in for the table: one account, whose profile can be written.
@pytest.fixture(autouse=True)
def account(monkeypatch) -> dict:
    stored = {"user": User("u_1"), "consented": False}

    async def read(engine, *given):
        return Account(stored["user"], stored["consented"])

    async def write(engine, user_id, program, mode, joined):
        stored.update(user=User(user_id, "student", program, mode, joined), consented=True)
        return await read(engine)

    monkeypatch.setattr(users, "sign_in", read)
    monkeypatch.setattr(users, "find", read)
    monkeypatch.setattr(users, "set_profile", write)
    return stored


def signed_in_as(client: TestClient, user: User) -> None:
    client.cookies.set(COOKIE, session_token(user))


# The state Google is given comes back to the callback.
def start(client: TestClient) -> str:
    sent = client.get("/auth/google/login")
    assert sent.status_code == 302 and "httponly" in sent.headers["set-cookie"].lower()
    return parse_qs(urlparse(sent.headers["location"]).query)["state"][0]


def test_a_sign_in_ends_with_a_session_cookie(client, monkeypatch) -> None:
    async def sign_in(code, redirect_uri, nonce):
        assert redirect_uri == "http://testserver/auth/google/callback" and nonce
        return "1122"

    monkeypatch.setattr(google, "sign_in", sign_in)

    back = client.get(f"/auth/google/callback?code=c&state={start(client)}")

    assert (back.status_code, back.headers["location"]) == (303, "/")
    assert user_of(client.cookies[COOKIE]).user_id == "u_1"
    cookie = back.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie


def test_an_account_outside_the_institute_gets_403(client, monkeypatch) -> None:
    async def sign_in(code, redirect_uri, nonce):
        raise AppError(ErrorCode.FORBIDDEN, "Use your institute account.")

    monkeypatch.setattr(google, "sign_in", sign_in)

    back = client.get(f"/auth/google/callback?code=c&state={start(client)}")

    assert back.status_code == 403 and COOKIE not in client.cookies


@pytest.mark.parametrize("state", ["another", ""])
def test_a_callback_this_browser_did_not_start_is_refused(client, state: str) -> None:
    start(client)

    back = client.get(f"/auth/google/callback?code=c&state={state}")

    assert back.status_code == 401 and COOKIE not in client.cookies


def test_a_callback_without_its_cookie_is_refused(client) -> None:
    assert client.get("/auth/google/callback?code=c&state=s").status_code == 401


def test_a_student_who_cancels_goes_back_to_the_app(client) -> None:
    back = client.get("/auth/google/callback?error=access_denied")

    assert (back.status_code, back.headers["location"]) == (303, "/")


def test_logout_clears_the_session(client) -> None:
    signed_in_as(client, User("u_1"))

    out = client.post("/auth/logout")

    assert out.status_code == 204 and f'{COOKIE}=""' in out.headers["set-cookie"]


def test_without_a_session_there_is_no_profile(client) -> None:
    assert client.get("/v1/me").status_code == 401
    client.cookies.set(COOKIE, session_token(User("u_1"))[:-2] + "xx")
    assert client.get("/v1/me").status_code == 401


def test_the_cohort_is_picked_with_consent_and_goes_into_the_cookie(client) -> None:
    signed_in_as(client, User("u_1"))
    before = client.get("/v1/me").json()

    profile = {"program": "MTech", "mode": "regular", "joined": 202507, "consent": True}
    saved = client.put("/v1/me/profile", json=profile)

    assert before["consented"] is False and "unofficial" in before["consent_notice"]
    assert saved.status_code == 200 and saved.json()["consented"] is True
    assert user_of(saved.cookies[COOKIE]).joined == 202507


@pytest.mark.parametrize(
    "change",
    [{"consent": False}, {"program": "BArch"}, {"joined": 202513}, {"mode": None}],
)
def test_a_profile_that_is_not_complete_and_consented_is_refused(client, change: dict) -> None:
    signed_in_as(client, User("u_1"))
    profile = {"program": "MTech", "mode": "regular", "joined": 202507, "consent": True}

    assert client.put("/v1/me/profile", json=profile | change).status_code == 422
