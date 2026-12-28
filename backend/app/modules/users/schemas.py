from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic.networks import EmailStr

Locale = Literal["fa", "en"]
ProfileVisibility = Literal["public", "followers", "private"]
SpoilerLevel = Literal["none", "moderate", "strict"]
Role = Literal["user", "moderator", "admin"]
UserStatus = Literal["active", "suspended", "deleted"]

_MAX_URL_LENGTH = 2048


def _validate_http_url(value: object) -> object:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("URL must be a string")
    stripped = value.strip()
    if not stripped:
        return None
    if len(stripped) > _MAX_URL_LENGTH:
        raise ValueError(f"URL must be at most {_MAX_URL_LENGTH} characters")
    parsed = urlsplit(stripped)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("URL must use http or https and include a host")
    return stripped


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=3, max_length=32, pattern=r"^[a-z0-9_]{3,32}$")
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str | None = Field(default=None, min_length=1, max_length=80)
    locale: Locale = "fa"

    @field_validator("username", mode="before")
    @classmethod
    def _normalize_username(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("email", mode="before")
    @classmethod
    def _normalize_email(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("display_name", mode="before")
    @classmethod
    def _normalize_display_name(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    @field_validator("password")
    @classmethod
    def _reject_blank_password(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Password cannot be blank")
        return value


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    identifier: str = Field(min_length=1, max_length=320)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("identifier", mode="before")
    @classmethod
    def _normalize_identifier(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class CsrfResponse(BaseModel):
    csrf_token: str


class ProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    display_name: str
    bio: str | None
    avatar_url: str | None
    banner_url: str | None
    locale: Locale
    profile_visibility: ProfileVisibility
    created_at: datetime
    updated_at: datetime


class PreferencesResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    preferred_locale: Locale
    preferred_region: str | None
    spoiler_level: SpoilerLevel
    autoplay_trailers: bool
    reduced_motion: bool
    recommendation_enabled: bool
    updated_at: datetime


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    username: str
    email: EmailStr | None
    role: Role
    status: UserStatus
    email_verified_at: datetime | None
    last_login_at: datetime | None
    created_at: datetime
    updated_at: datetime
    profile: ProfileResponse
    preferences: PreferencesResponse


class ProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, min_length=1, max_length=80)
    bio: str | None = Field(default=None, max_length=500)
    avatar_url: str | None = None
    banner_url: str | None = None
    locale: Locale | None = None
    profile_visibility: ProfileVisibility | None = None

    @field_validator("display_name", mode="before")
    @classmethod
    def _strip_display_name(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("avatar_url", "banner_url", mode="before")
    @classmethod
    def _normalize_url(cls, value: object) -> object:
        return _validate_http_url(value)

    @model_validator(mode="after")
    def _reject_null_for_required_fields(self) -> ProfileUpdateRequest:
        for field_name in ("display_name", "locale", "profile_visibility"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null")
        return self


class PreferencesUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preferred_locale: Locale | None = None
    preferred_region: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    spoiler_level: SpoilerLevel | None = None
    autoplay_trailers: bool | None = None
    reduced_motion: bool | None = None
    recommendation_enabled: bool | None = None

    @field_validator("preferred_region", mode="before")
    @classmethod
    def _normalize_region(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, str):
            stripped = value.strip().upper()
            return stripped or None
        return value

    @model_validator(mode="after")
    def _reject_null_for_required_fields(self) -> PreferencesUpdateRequest:
        non_nullable = (
            "preferred_locale",
            "spoiler_level",
            "autoplay_trailers",
            "reduced_motion",
            "recommendation_enabled",
        )
        for field_name in non_nullable:
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null")
        return self


class DeleteAccountRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1, max_length=128)


__all__ = [
    "CsrfResponse",
    "DeleteAccountRequest",
    "LoginRequest",
    "PreferencesResponse",
    "PreferencesUpdateRequest",
    "ProfileResponse",
    "ProfileUpdateRequest",
    "RegisterRequest",
    "UserResponse",
]
