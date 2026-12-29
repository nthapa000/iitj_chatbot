"""Sign-in, sign-out and the profile (DESIGN section 8.1)."""

import hmac
import secrets
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import AfterValidator, BaseModel, Field

from app.corpus.public import Mode, Program
from app.identity import google, users
from app.identity.session import (
    clear_session,
    current_user,
    secure_cookies,
    set_cookie,
    set_session,
)
from app.identity.tokens import User, issue, read
from app.identity.users import Account
from app.shared.public import AppError, ErrorCode, get_engine

LOGIN_COOKIE = "askiitj_login"
LOGIN = "login"
LOGIN_MINUTES = 10
# Shown before the profile is first saved (NFR7). It promises only what is built.
CONSENT_NOTICE = (
    "AskIITJ is an unofficial student project. It keeps your programme, mode and joining month, "
    "and your questions with phone, roll and ID numbers masked. A masked question may be sent to "
    "a hosted model service to write the answer. Questions are deleted after 180 days, and you "
    "can delete all your data from your profile."
)

router = APIRouter()


def ends_in_a_month(joined: int) -> int:
    if not 1 <= joined % 100 <= 12:
        raise ValueError("joined is the joining month as YYYYMM")
    return joined


# The month a student joined.
Joined = Annotated[int, Field(ge=200801, le=209912), AfterValidator(ends_in_a_month)]


class Profile(BaseModel):
    user_id: str
    role: str
    program: str | None
    mode: str | None
    joined: int | None
    consented: bool
    consent_notice: str = CONSENT_NOTICE


class ProfileIn(BaseModel):
    program: Program
    mode: Mode
    joined: Joined
    consent: Literal[True]


# Where Google sends the student back: this same site.
def redirect_uri(request: Request) -> str:
    scheme = "https" if secure_cookies() else request.url.scheme
    return f"{scheme}://{request.headers['host']}/auth/google/callback"


# The state and nonce are kept in the browser, signed, so no server state is needed.
@router.get("/auth/google/login")
async def login(request: Request) -> RedirectResponse:
    state, nonce = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    response = RedirectResponse(google.login_url(redirect_uri(request), state, nonce), 302)
    kept = issue({"state": state, "nonce": nonce}, LOGIN, LOGIN_MINUTES)
    set_cookie(response, LOGIN_COOKIE, kept, LOGIN_MINUTES, path="/auth")
    return response


# Only the browser that started this sign-in may finish it, or someone could be signed in to
# another person's account.
@router.get("/auth/google/callback")
async def callback(
    request: Request, code: str | None = None, state: str | None = None
) -> RedirectResponse:
    response = RedirectResponse("/", 303)
    response.delete_cookie(LOGIN_COOKIE, path="/auth")
    if not code:  # the student closed Google's page
        return response
    started = read(request.cookies.get(LOGIN_COOKIE, ""), LOGIN)
    if not started or not hmac.compare_digest(started["state"].encode(), (state or "").encode()):
        raise google.not_signed_in()
    sub = await google.sign_in(code, redirect_uri(request), started["nonce"])
    set_session(response, (await users.sign_in(get_engine(), sub)).user)
    return response


@router.post("/auth/logout", status_code=204)
async def logout(response: Response) -> None:
    clear_session(response)


# The signed-in student; a guest is asked to sign in.
async def signed_in(user: Annotated[User | None, Depends(current_user)]) -> User:
    if user is None:
        raise AppError(ErrorCode.UNAUTHENTICATED, "Please sign in to continue.")
    return user


# A session whose account is gone is no longer a session.
def profile_of(account: Account | None) -> Profile:
    if account is None:
        raise AppError(ErrorCode.UNAUTHENTICATED, "Please sign in again.")
    user = account.user
    known = {"program": user.program, "mode": user.mode, "joined": user.joined}
    return Profile(user_id=user.user_id, role=user.role, consented=account.consented, **known)


@router.get("/v1/me")
async def me(user: Annotated[User, Depends(signed_in)]) -> Profile:
    return profile_of(await users.find(get_engine(), user.user_id))


# The cookie is made again, so that the next question already uses the new cohort.
@router.put("/v1/me/profile")
async def put_profile(
    body: ProfileIn, response: Response, user: Annotated[User, Depends(signed_in)]
) -> Profile:
    cohort = (body.program, body.mode, body.joined)
    account = await users.set_profile(get_engine(), user.user_id, *cohort)
    profile = profile_of(account)
    set_session(response, account.user)
    return profile
