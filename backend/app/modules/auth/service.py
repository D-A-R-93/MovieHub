from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError
from app.core.time import utcnow
from app.modules.audit.repository import AuditRepository
from app.modules.auth.models import AuthSession
from app.modules.auth.rate_limit import RateLimiter
from app.modules.auth.repository import AuthSessionRepository
from app.modules.auth.security import (
    InvalidAccessTokenError,
    create_access_token,
    decode_access_token,
    generate_csrf_token,
    generate_opaque_token,
    hash_password_async,
    hash_token,
    needs_rehash,
    verify_dummy_password_async,
    verify_password_async,
)
from app.modules.users.models import User, UserIdentity, UserPreferences, UserProfile
from app.modules.users.repository import UserRepository
from app.modules.users.schemas import LoginRequest, RegisterRequest

_INVALID_CREDENTIALS_MESSAGE = "Invalid username or password."
_INVALID_REFRESH_MESSAGE = "Refresh token is missing, invalid, or expired."


def _invalid_credentials() -> AppError:
    return AppError(401, "invalid_credentials", _INVALID_CREDENTIALS_MESSAGE)


def _invalid_refresh_token() -> AppError:
    return AppError(401, "invalid_refresh_token", _INVALID_REFRESH_MESSAGE)


@dataclass(frozen=True, slots=True)
class RequestContext:
    ip_hash: str | None
    user_agent: str | None
    request_id: str | None

    @property
    def rate_limit_subject(self) -> str:
        return self.ip_hash or "unknown"


@dataclass(frozen=True, slots=True)
class AuthResult:
    user: User
    access_token: str
    refresh_token: str
    csrf_token: str


class AuthService:
    def __init__(
        self,
        *,
        session: AsyncSession,
        settings: Settings,
        rate_limiter: RateLimiter,
    ) -> None:
        self._session = session
        self._settings = settings
        self._rate_limiter = rate_limiter
        self._users = UserRepository(session)
        self._sessions = AuthSessionRepository(session)
        self._audit = AuditRepository(session)

    @property
    def _jwt_secret(self) -> str:
        return self._settings.jwt_secret.get_secret_value()

    async def register(self, payload: RegisterRequest, ctx: RequestContext) -> AuthResult:
        await self._rate_limiter.check(
            scope="register",
            subject=ctx.rate_limit_subject,
            max_attempts=self._settings.auth_register_max_attempts,
            window_seconds=self._settings.auth_register_window_seconds,
        )

        username = payload.username.strip().lower()
        email = str(payload.email).strip().lower()

        if await self._users.username_exists(username):
            raise AppError(409, "username_taken", "Username is already taken.")
        if await self._users.email_exists(email) or await self._users.identity_exists(
            "email", email
        ):
            raise AppError(409, "email_taken", "Email is already registered.")

        password_hash = await hash_password_async(payload.password)
        now = utcnow()
        display_name = payload.display_name or username
        user = User(
            username=username,
            email=email,
            password_hash=password_hash,
            role="user",
            status="active",
            last_login_at=now,
            profile=UserProfile(
                display_name=display_name,
                bio=None,
                avatar_url=None,
                banner_url=None,
                locale=payload.locale,
                profile_visibility="public",
                created_at=now,
                updated_at=now,
            ),
            preferences=UserPreferences(
                preferred_locale=payload.locale,
                preferred_region=None,
                spoiler_level="moderate",
                autoplay_trailers=False,
                reduced_motion=False,
                recommendation_enabled=True,
                updated_at=now,
            ),
            identities=[
                UserIdentity(
                    provider="email",
                    provider_subject=email,
                    provider_username=None,
                    created_at=now,
                    last_used_at=now,
                )
            ],
        )

        try:
            self._users.add(user)
            await self._session.flush()
            result = await self._issue_session(user, ctx=ctx, now=now)
            self._audit.add(
                action="auth.register",
                actor_user_id=user.id,
                entity_type="user",
                entity_id=user.id,
                request_id=ctx.request_id,
                ip_hash=ctx.ip_hash,
                metadata={},
            )
            await self._session.commit()
        except IntegrityError as exc:
            await self._session.rollback()
            if await self._users.username_exists(username):
                raise AppError(409, "username_taken", "Username is already taken.") from exc
            if await self._users.email_exists(email) or await self._users.identity_exists(
                "email", email
            ):
                raise AppError(409, "email_taken", "Email is already registered.") from exc
            raise
        return result

    async def login(self, payload: LoginRequest, ctx: RequestContext) -> AuthResult:
        await self._rate_limiter.check(
            scope="login-ip",
            subject=ctx.rate_limit_subject,
            max_attempts=self._settings.auth_login_max_attempts,
            window_seconds=self._settings.auth_login_window_seconds,
        )
        identifier = payload.identifier.strip()
        await self._rate_limiter.check(
            scope="login-identifier",
            subject=identifier.lower(),
            max_attempts=self._settings.auth_login_max_attempts,
            window_seconds=self._settings.auth_login_window_seconds,
        )

        user = await self._users.get_by_identifier(identifier)
        if user is None:
            await verify_dummy_password_async(payload.password)
            await self._record_login_failure(ctx)
            raise _invalid_credentials()

        password_hash = user.password_hash
        if password_hash is None:
            await verify_dummy_password_async(payload.password)
            await self._record_login_failure(ctx)
            raise _invalid_credentials()

        password_valid = await verify_password_async(password_hash, payload.password)
        if not password_valid or user.status != "active" or user.deleted_at is not None:
            await self._record_login_failure(ctx)
            raise _invalid_credentials()

        now = utcnow()
        if needs_rehash(password_hash):
            user.password_hash = await hash_password_async(payload.password)
        user.last_login_at = now
        result = await self._issue_session(user, ctx=ctx, now=now)
        self._audit.add(
            action="auth.login",
            actor_user_id=user.id,
            entity_type="user",
            entity_id=user.id,
            request_id=ctx.request_id,
            ip_hash=ctx.ip_hash,
            metadata={},
        )
        await self._session.commit()
        return result

    async def refresh(self, refresh_token: str | None, ctx: RequestContext) -> AuthResult:
        await self._rate_limiter.check(
            scope="refresh",
            subject=ctx.rate_limit_subject,
            max_attempts=self._settings.auth_refresh_max_attempts,
            window_seconds=self._settings.auth_refresh_window_seconds,
        )
        if not refresh_token:
            raise _invalid_refresh_token()

        auth_session = await self._sessions.get_by_refresh_token_hash(hash_token(refresh_token))
        if auth_session is None:
            raise _invalid_refresh_token()

        now = utcnow()
        if auth_session.revoked_at is not None:
            await self._handle_refresh_reuse(auth_session, ctx, now)
            raise _invalid_refresh_token()

        if auth_session.expires_at <= now:
            raise _invalid_refresh_token()

        user = await self._users.get_by_id(auth_session.user_id)
        if user is None or user.status != "active" or user.deleted_at is not None:
            reason = "account_deleted" if user is None or user.status == "deleted" else "admin"
            auth_session.revoked_at = now
            auth_session.revoked_reason = reason
            await self._session.commit()
            raise _invalid_refresh_token()

        auth_session.revoked_at = now
        auth_session.revoked_reason = "rotated"
        auth_session.last_used_at = now

        result = await self._issue_session(user, ctx=ctx, now=now)
        await self._session.commit()
        return result

    async def logout(
        self,
        *,
        refresh_token: str | None,
        access_token: str | None,
        ctx: RequestContext,
    ) -> None:
        auth_session: AuthSession | None = None
        if refresh_token:
            auth_session = await self._sessions.get_by_refresh_token_hash(hash_token(refresh_token))
        if auth_session is None and access_token:
            try:
                claims = decode_access_token(access_token, secret=self._jwt_secret)
            except InvalidAccessTokenError:
                claims = None
            if claims is not None:
                candidate = await self._sessions.get_by_id(claims.session_id)
                if candidate is not None and candidate.user_id == claims.user_id:
                    auth_session = candidate

        if auth_session is None or auth_session.revoked_at is not None:
            return

        now = utcnow()
        auth_session.revoked_at = now
        auth_session.revoked_reason = "logout"
        auth_session.last_used_at = now
        self._audit.add(
            action="auth.logout",
            actor_user_id=auth_session.user_id,
            entity_type="auth_session",
            entity_id=auth_session.id,
            request_id=ctx.request_id,
            ip_hash=ctx.ip_hash,
            metadata={},
        )
        await self._session.commit()

    async def delete_account(
        self,
        *,
        user: User,
        current_password: str,
        ctx: RequestContext,
    ) -> None:
        password_hash = user.password_hash
        if password_hash is None or not await verify_password_async(
            password_hash, current_password
        ):
            raise AppError(403, "invalid_password", "Current password is incorrect.")

        now = utcnow()
        revoked_sessions = await self._sessions.revoke_all_for_user(
            user.id,
            reason="account_deleted",
            revoked_at=now,
        )

        user.status = "deleted"
        user.deleted_at = now
        user.username = f"deleted_{uuid.uuid4().hex[:16]}"
        user.email = None
        user.password_hash = None
        user.email_verified_at = None
        user.updated_at = now
        if user.profile is not None:
            user.profile.display_name = "Deleted user"
            user.profile.bio = None
            user.profile.avatar_url = None
            user.profile.banner_url = None
            user.profile.profile_visibility = "private"
            user.profile.updated_at = now
        if user.preferences is not None:
            user.preferences.recommendation_enabled = False
            user.preferences.preferred_region = None
            user.preferences.updated_at = now
        await self._users.delete_identities(user.id)
        self._audit.add(
            action="user.account_deleted",
            actor_user_id=user.id,
            entity_type="user",
            entity_id=user.id,
            request_id=ctx.request_id,
            ip_hash=ctx.ip_hash,
            metadata={"sessions_revoked": revoked_sessions},
        )
        await self._session.commit()

    async def _record_login_failure(self, ctx: RequestContext) -> None:
        self._audit.add(
            action="auth.login_failed",
            actor_user_id=None,
            entity_type=None,
            entity_id=None,
            request_id=ctx.request_id,
            ip_hash=ctx.ip_hash,
            metadata={"reason": "invalid_credentials"},
        )
        await self._session.commit()

    async def _handle_refresh_reuse(
        self,
        auth_session: AuthSession,
        ctx: RequestContext,
        now: datetime,
    ) -> None:
        revoked_sessions = await self._sessions.revoke_all_for_user(
            auth_session.user_id,
            reason="reuse_detected",
            revoked_at=now,
        )
        self._audit.add(
            action="auth.refresh_reuse_detected",
            actor_user_id=auth_session.user_id,
            entity_type="auth_session",
            entity_id=auth_session.id,
            request_id=ctx.request_id,
            ip_hash=ctx.ip_hash,
            metadata={"revoked_sessions": revoked_sessions},
        )
        await self._session.commit()

    async def _issue_session(
        self,
        user: User,
        *,
        ctx: RequestContext,
        now: datetime,
    ) -> AuthResult:
        refresh_token = generate_opaque_token()
        auth_session = AuthSession(
            user_id=user.id,
            refresh_token_hash=hash_token(refresh_token),
            user_agent=ctx.user_agent,
            ip_hash=ctx.ip_hash,
            created_at=now,
            last_used_at=now,
            expires_at=now + timedelta(seconds=self._settings.refresh_token_ttl_seconds),
        )
        self._sessions.add(auth_session)
        await self._session.flush()
        access_token, _ = create_access_token(
            user_id=user.id,
            session_id=auth_session.id,
            secret=self._jwt_secret,
            ttl_seconds=self._settings.access_token_ttl_seconds,
            now=now,
        )
        return AuthResult(
            user=user,
            access_token=access_token,
            refresh_token=refresh_token,
            csrf_token=generate_csrf_token(),
        )
