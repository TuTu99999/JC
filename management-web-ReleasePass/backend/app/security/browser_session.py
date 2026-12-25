"""Opt-in browser session recovery; normal API calls still require Bearer auth."""

from time import time

from fastapi import Request, Response

from app.errors import ApiError, ErrorCode

COOKIE_NAME = "releasepass_session"


def require_browser(request: Request) -> None:
    settings = request.app.state.settings
    allowed = settings.browser_session_origins
    if not allowed and settings.app_env != "prod":
        allowed = ["http://localhost:5173", "http://127.0.0.1:5173"]
    if (
        request.headers.get("X-ReleasePass-Browser") != "1"
        or request.headers.get("Origin") not in allowed
        or request.headers.get("Sec-Fetch-Site") == "cross-site"
    ):
        raise ApiError(403, ErrorCode.FORBIDDEN, "Browser session origin is not allowed.")


def no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"


def remember(request: Request, response: Response, token: str, expires_at: int) -> None:
    no_store(response)
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=max(0, expires_at - int(time())),
        path="/",
        httponly=True,
        secure=request.app.state.settings.app_env == "prod" or request.url.scheme == "https",
        samesite="strict",
    )


def forget(request: Request, response: Response) -> None:
    no_store(response)
    response.delete_cookie(
        COOKIE_NAME,
        path="/",
        httponly=True,
        secure=request.app.state.settings.app_env == "prod" or request.url.scheme == "https",
        samesite="strict",
    )
