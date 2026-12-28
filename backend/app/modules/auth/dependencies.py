from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import Depends, Request

from app.api.dependencies import DbSessionDep, SettingsDep
from app.core.errors import AppError
from app.core.time import utcnow
from app.modules.auth.cookies import ACCESS_COOKIE_NAME, CSRF_COOKIE_NAME, CSRF_HEADER_NAME
from app.modules.auth.models import AuthSession
from app.modules.auth.rate_limit import RateLimiter
from app.modules.auth.repository import AuthSessionRepository
from app.modules.auth.security import (
    InvalidAccessTokenError,
    csrf_tokens_match,
    decode_access_token,
    hash_ip_address,
)
from app.modules.auth.service import AuthService, RequestContext
from app.modules.users.models import User
from app.modules.users.repository import UserRepository
from app.modules.users.service import UserService

AuthMethod = Literal["cookie", "bearer"]


@dataclass(frozen=True, slots=True)
class AuthContext:
    user: User
    session: AuthSession
    auth_method: AuthMethod


def _unauthorized() -> AppError:
    return AppError(
        401,
        "unauthorized",
        "Authentication is required.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def _extract_access_token(request: Request) -> tuple[str, AuthMethod]:
    authorization = request.headers.get("authorization")
    if authorization is not None:
        scheme, _, credentials = authorization.partition(" ")
        if scheme.lower() != "bearer" or not credentials.strip():
            raise _unauthorized()
        return credentials.strip(), "bearer"
    cookie_token = request.cookies.get(ACCESS_COOKIE_NAME)
    if cookie_token:
        return cookie_token, "cookie"
    raise _unauthorized()


def verify_csrf(request: Request) -> None:
    cookie_token = request.cookies.get(CSRF_COOKIE_NAME)
    header_token = request.headers.get(CSRF_HEADER_NAME)
    if not csrf_tokens_match(cookie_token, header_token):
        raise AppError(403, "csrf_failed", "CSRF validation failed.")


async def get_current_auth(
    request: Request,
    session: DbSessionDep,
    settings: SettingsDep,
) -> AuthContext:
    token, auth_method = _extract_access_token(request)
    secret = settings.jwt_secret.get_secret_value()
    try:
        claims = decode_access_token(token, secret=secret)
    except InvalidAccessTokenError as exc:
        raise _unauthorized() from exc

    sessions = AuthSessionRepository(session)
    auth_session = await sessions.get_by_id(claims.session_id)
    now = utcnow()
    if (
        auth_session is None
        or auth_session.user_id != claims.user_id
        or auth_session.revoked_at is not None
        or auth_session.expires_at <= now
    ):
        raise _unauthorized()

    user = await UserRepository(session).get_by_id(claims.user_id)
    if user is None or user.status != "active" or user.deleted_at is not None:
        raise _unauthorized()

    return AuthContext(user=user, session=auth_session, auth_method=auth_method)


async def require_cookie_auth_csrf(
    request: Request,
    auth: Annotated[AuthContext, Depends(get_current_auth)],
) -> AuthContext:
    """Require CSRF for cookie-authenticated unsafe requests; Bearer skips it."""

    if auth.auth_method == "cookie":
        verify_csrf(request)
    return auth


def get_client_ip(request: Request) -> str:
    real_ip = request.headers.get("x-real-ip")
    if real_ip and real_ip.strip():
        return real_ip.strip()
    if request.client is not None and request.client.host:
        return request.client.host
    return ""


def get_request_context(request: Request, settings: SettingsDep) -> RequestContext:
    ip_address = get_client_ip(request)
    secret = settings.jwt_secret.get_secret_value()
    ip_hash = hash_ip_address(secret, ip_address) if ip_address else None
    user_agent_header = request.headers.get("user-agent")
    user_agent = user_agent_header[:512] if user_agent_header else None
    raw_request_id = getattr(request.state, "request_id", None)
    request_id = raw_request_id if isinstance(raw_request_id, str) else None
    return RequestContext(ip_hash=ip_hash, user_agent=user_agent, request_id=request_id)


def get_auth_service(
    request: Request,
    session: DbSessionDep,
    settings: SettingsDep,
) -> AuthService:
    rate_limiter = RateLimiter(
        request.app.state.redis,
        secret=settings.jwt_secret.get_secret_value(),
        enabled=settings.auth_rate_limit_enabled,
    )
    return AuthService(session=session, settings=settings, rate_limiter=rate_limiter)


def get_user_service(session: DbSessionDep) -> UserService:
    return UserService(session)


CurrentAuthDep = Annotated[AuthContext, Depends(get_current_auth)]
CookieAuthDep = Annotated[AuthContext, Depends(require_cookie_auth_csrf)]
RequestContextDep = Annotated[RequestContext, Depends(get_request_context)]
AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
UserServiceDep = Annotated[UserService, Depends(get_user_service)]
