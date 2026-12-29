"""Sign in with a Google account of the institute (OpenID Connect, PR 6.1.1).

The id token is trusted only when Google signed it, it was made for this app and this sign-in,
and it belongs to the institute's domain. The `hd` in the login link is only a hint to Google.
"""

import logging
from urllib.parse import urlencode

import httpx
import jwt

from app.config import Settings
from app.shared.public import AppError, ErrorCode

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
CERTS_URL = "https://www.googleapis.com/oauth2/v3/certs"
ISSUERS = ["https://accounts.google.com", "accounts.google.com"]
TIMEOUT_SECONDS = 5

log = logging.getLogger("askiitj.identity")


def not_signed_in() -> AppError:
    return AppError(ErrorCode.UNAUTHENTICATED, "Sign-in did not work. Please try again.")


def client_id() -> str:
    configured = Settings().google_client_id
    if not configured:
        raise AppError(ErrorCode.UPSTREAM_UNAVAILABLE, "Sign-in is not set up yet.")
    return configured


# Where the student's browser goes to choose an account.
def login_url(redirect_uri: str, state: str, nonce: str) -> str:
    asked = {
        "client_id": client_id(),
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "openid email",
        "state": state,
        "nonce": nonce,
        "hd": Settings().google_allowed_domain,
        "prompt": "select_account",
    }
    return f"{AUTH_URL}?{urlencode(asked)}"


# Trade the code for the id token, and read the keys it may be signed with.
async def fetch(code: str, redirect_uri: str) -> tuple[str, list[dict]]:
    secret = Settings().google_client_secret.get_secret_value()
    asked = {"code": code, "client_id": client_id(), "client_secret": secret}
    asked |= {"redirect_uri": redirect_uri, "grant_type": "authorization_code"}
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
            traded = await client.post(TOKEN_URL, data=asked)
            if traded.is_client_error:
                raise not_signed_in()
            certs = await client.get(CERTS_URL)
        traded.raise_for_status()
        certs.raise_for_status()
        return traded.json()["id_token"], certs.json()["keys"]
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as error:
        log.error("google sign-in unavailable", extra={"error_type": type(error).__name__})
        message = "Sign-in is not available just now. Please try again in a moment."
        raise AppError(ErrorCode.UPSTREAM_UNAVAILABLE, message) from error


# The claims of a token Google signed for this app; anything else signs nobody in.
def verified(token: str, keys: list[dict]) -> dict:
    try:
        kid = jwt.get_unverified_header(token).get("kid")
        key = next(jwt.PyJWK(key, "RS256") for key in keys if key.get("kid") == kid)
        needed = {"require": ["exp", "sub"]}
        return jwt.decode(
            token, key, ["RS256"], audience=client_id(), issuer=ISSUERS, options=needed
        )
    except (jwt.PyJWTError, StopIteration) as error:
        log.warning("id token refused", extra={"error_type": type(error).__name__})
        raise not_signed_in() from error


# Google's id of the institute account that answered this sign-in.
async def sign_in(code: str, redirect_uri: str, nonce: str) -> str:
    claims = verified(*await fetch(code, redirect_uri))
    if claims.get("nonce") != nonce:
        raise not_signed_in()
    domain = Settings().google_allowed_domain
    email = str(claims.get("email", "")).lower()
    institute = claims.get("hd") == domain and email.endswith(f"@{domain}")
    if not institute or claims.get("email_verified") is not True:
        raise AppError(ErrorCode.FORBIDDEN, f"Please sign in with your @{domain} account.")
    return claims["sub"]
