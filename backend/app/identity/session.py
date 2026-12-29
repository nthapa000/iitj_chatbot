"""The session cookie: set at sign-in, read on every request, cleared at sign-out (PR 6.1.2)."""

from fastapi import Request, Response

from app.config import Settings
from app.identity.tokens import User, session_token, user_of

COOKIE = "askiitj_session"


# Cookies travel over HTTPS only, except on a developer's machine.
def secure_cookies() -> bool:
    settings = Settings()
    return settings.app_env != "dev" or settings.vercel_env in ("production", "preview")


# Out of reach of scripts, and not sent along with another site's requests.
def set_cookie(response: Response, name: str, value: str, minutes: int, path: str = "/") -> None:
    response.set_cookie(
        name,
        value,
        max_age=minutes * 60,
        path=path,
        httponly=True,
        samesite="lax",
        secure=secure_cookies(),
    )


def set_session(response: Response, user: User) -> None:
    set_cookie(response, COOKIE, session_token(user), Settings().jwt_ttl_minutes)


def clear_session(response: Response) -> None:
    response.delete_cookie(COOKIE, path="/")


# The signed-in student, None for a guest, and 401 for a cookie that cannot be trusted.
async def current_user(request: Request) -> User | None:
    token = request.cookies.get(COOKIE)
    return user_of(token) if token else None
