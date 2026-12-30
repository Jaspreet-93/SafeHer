import hmac
import secrets

from fastapi import Request, Response

from app.core.config import settings
from app.core.errors import ForbiddenException

REFRESH_COOKIE_NAME = "safeher_refresh_token"
CSRF_COOKIE_NAME = "safeher_csrf_token"
CSRF_HEADER_NAME = "X-CSRF-Token"


def _is_secure_cookie() -> bool:
    return settings.APP_ENV.lower() == "production"


def set_auth_cookies(response: Response, refresh_token: str) -> str:
    """
    Sets an httpOnly refresh-token cookie and a double-submit CSRF cookie.
    JavaScript can read only the CSRF cookie, never the refresh token.
    """
    max_age = settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400
    secure = _is_secure_cookie()
    csrf_token = secrets.token_urlsafe(24)

    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        max_age=max_age,
        httponly=True,
        secure=secure,
        samesite="lax",
        path=f"{settings.API_V1_PREFIX}/auth",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        max_age=max_age,
        httponly=False,
        secure=secure,
        samesite="lax",
        path="/",
    )
    return csrf_token


def clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(key=REFRESH_COOKIE_NAME, path=f"{settings.API_V1_PREFIX}/auth")
    response.delete_cookie(key=CSRF_COOKIE_NAME, path="/")


def extract_refresh_token_with_csrf(request: Request, body_token: str | None) -> str | None:
    """
    Supports both JSON body tokens (mobile/CLI clients) and httpOnly cookies (browsers).
    Cookie-based requests MUST pass a matching X-CSRF-Token header (double-submit defense).
    """
    if body_token:
        return body_token

    cookie_token = request.cookies.get(REFRESH_COOKIE_NAME)
    if not cookie_token:
        return None

    csrf_cookie = request.cookies.get(CSRF_COOKIE_NAME)
    csrf_header = request.headers.get(CSRF_HEADER_NAME)
    if not csrf_cookie or not csrf_header or not hmac.compare_digest(csrf_cookie, csrf_header):
        raise ForbiddenException("Invalid or missing CSRF token for cookie-authenticated request.")
    return cookie_token
