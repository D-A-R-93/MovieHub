from __future__ import annotations

from fastapi import Response

from app.core.config import Settings

ACCESS_COOKIE_NAME = "mh_access"
REFRESH_COOKIE_NAME = "mh_refresh"
CSRF_COOKIE_NAME = "mh_csrf"
CSRF_HEADER_NAME = "X-CSRF-Token"


def refresh_cookie_path(settings: Settings) -> str:
    return f"{settings.api_v1_prefix}/auth"


def set_csrf_cookie(response: Response, *, csrf_token: str, settings: Settings) -> None:
    response.set_cookie(
        CSRF_COOKIE_NAME,
        csrf_token,
        max_age=settings.refresh_token_ttl_seconds,
        httponly=False,
        secure=settings.is_production,
        samesite="lax",
        path="/",
    )


def set_auth_cookies(
    response: Response,
    *,
    access_token: str,
    refresh_token: str,
    csrf_token: str,
    settings: Settings,
) -> None:
    secure = settings.is_production
    response.set_cookie(
        ACCESS_COOKIE_NAME,
        access_token,
        max_age=settings.access_token_ttl_seconds,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        REFRESH_COOKIE_NAME,
        refresh_token,
        max_age=settings.refresh_token_ttl_seconds,
        httponly=True,
        secure=secure,
        samesite="lax",
        path=refresh_cookie_path(settings),
    )
    set_csrf_cookie(response, csrf_token=csrf_token, settings=settings)


def clear_auth_cookies(response: Response, settings: Settings) -> None:
    secure = settings.is_production
    response.delete_cookie(
        ACCESS_COOKIE_NAME,
        path="/",
        secure=secure,
        httponly=True,
        samesite="lax",
    )
    response.delete_cookie(
        REFRESH_COOKIE_NAME,
        path=refresh_cookie_path(settings),
        secure=secure,
        httponly=True,
        samesite="lax",
    )
    response.delete_cookie(
        CSRF_COOKIE_NAME,
        path="/",
        secure=secure,
        httponly=False,
        samesite="lax",
    )
