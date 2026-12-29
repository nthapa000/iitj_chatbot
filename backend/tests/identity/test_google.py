"""Google sign-in: only an institute account, proved by a token Google signed (PR 6.1.1)."""

import time
from urllib.parse import parse_qs, urlparse

import httpx
import jwt
import pytest
import respx
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from app.identity import google
from app.shared.public import AppError, ErrorCode

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
JWK = RSAAlgorithm.to_jwk(KEY.public_key(), as_dict=True) | {"kid": "k1"}


@pytest.fixture(autouse=True)
def configured(monkeypatch) -> None:
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "client-1")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "placeholder")


def id_token(key=KEY, **changed) -> str:
    claims = {"iss": "https://accounts.google.com", "aud": "client-1", "sub": "1122"}
    claims |= {"exp": int(time.time()) + 300, "nonce": "n1", "hd": "iitj.ac.in"}
    claims |= {"email": "someone@iitj.ac.in", "email_verified": True} | changed
    kept = {name: value for name, value in claims.items() if value is not None}
    return jwt.encode(kept, key, "RS256", headers={"kid": "k1"})


def google_answers(token: str) -> None:
    respx.post(google.TOKEN_URL).respond(json={"id_token": token})
    respx.get(google.CERTS_URL).respond(json={"keys": [JWK]})


def test_the_student_is_sent_to_google_for_an_institute_account() -> None:
    url = urlparse(google.login_url("https://x.example/auth/google/callback", "s1", "n1"))
    asked = parse_qs(url.query)

    assert url.netloc == "accounts.google.com"
    assert (asked["client_id"], asked["hd"]) == (["client-1"], ["iitj.ac.in"])
    assert (asked["state"], asked["nonce"], asked["scope"]) == (["s1"], ["n1"], ["openid email"])


@respx.mock
async def test_an_institute_account_gives_its_google_id() -> None:
    google_answers(id_token())

    assert await google.sign_in("code", "https://x.example/cb", "n1") == "1122"


@pytest.mark.parametrize(
    "claims",
    [
        {"hd": None},  # a personal gmail account
        {"hd": "example.com", "email": "a@example.com"},
        {"email": "a@example.com"},
        {"email": "a@notiitj.ac.in"},
        {"email_verified": False},
    ],
)
@respx.mock
async def test_any_other_account_is_forbidden(claims: dict) -> None:
    google_answers(id_token(**claims))

    with pytest.raises(AppError) as refused:
        await google.sign_in("code", "https://x.example/cb", "n1")

    assert refused.value.code == ErrorCode.FORBIDDEN


@pytest.mark.parametrize(
    "token",
    [
        lambda: id_token(nonce="another"),
        lambda: id_token(aud="someone-else"),
        lambda: id_token(iss="https://evil.example"),
        lambda: id_token(exp=int(time.time()) - 60),
        lambda: id_token(exp=None),
        lambda: id_token(key=OTHER_KEY),
        lambda: "not a token",
    ],
)
@respx.mock
async def test_a_token_that_does_not_check_out_signs_nobody_in(token) -> None:
    google_answers(token())

    with pytest.raises(AppError) as refused:
        await google.sign_in("code", "https://x.example/cb", "n1")

    assert refused.value.code == ErrorCode.UNAUTHENTICATED


@respx.mock
async def test_a_code_google_rejects_and_google_being_down_are_told_apart() -> None:
    respx.post(google.TOKEN_URL).respond(400, json={"error": "invalid_grant"})
    with pytest.raises(AppError) as rejected:
        await google.sign_in("code", "https://x.example/cb", "n1")
    respx.post(google.TOKEN_URL).mock(side_effect=httpx.ConnectTimeout("slow"))
    with pytest.raises(AppError) as down:
        await google.sign_in("code", "https://x.example/cb", "n1")

    assert rejected.value.code == ErrorCode.UNAUTHENTICATED
    assert down.value.code == ErrorCode.UPSTREAM_UNAVAILABLE


def test_without_a_client_id_sign_in_is_not_offered(monkeypatch) -> None:
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "")

    with pytest.raises(AppError) as refused:
        google.login_url("https://x.example/cb", "s", "n")

    assert refused.value.code == ErrorCode.UPSTREAM_UNAVAILABLE
