from __future__ import annotations

import re
from enum import StrEnum
from functools import lru_cache
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy.engine import make_url


class AppEnvironment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]

_HOSTNAME = re.compile(
    r"(?=.{1,253}$)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    r"(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*"
)
_PROVIDER_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables.

    No connections are opened here; constructing settings only validates values.
    """

    model_config = SettingsConfigDict(
        env_file=None,
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "MovieHub API"
    app_version: str = "0.1.0"
    app_env: AppEnvironment = AppEnvironment.DEVELOPMENT
    log_level: LogLevel = "INFO"

    database_url: str
    redis_url: str
    celery_broker_url: str
    celery_result_backend: str

    jwt_secret: SecretStr

    api_v1_prefix: str = "/api/v1"
    # NoDecode keeps pydantic-settings from JSON-decoding list env vars so the
    # comma-separated validator below handles both "a,b" and an empty value.
    cors_allowed_origins: Annotated[list[str], NoDecode] = Field(default_factory=list)
    allowed_hosts: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["localhost", "127.0.0.1", "testserver"]
    )

    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=5, ge=0, le=50)
    db_pool_timeout_seconds: float = Field(default=5.0, gt=0, le=60)
    db_connect_timeout_seconds: float = Field(default=3.0, gt=0, le=30)
    redis_connect_timeout_seconds: float = Field(default=2.0, gt=0, le=30)
    readiness_timeout_seconds: float = Field(default=1.5, gt=0, le=10)

    access_token_ttl_seconds: int = Field(default=900, ge=60, le=86400)
    refresh_token_ttl_seconds: int = Field(default=2592000, ge=300, le=31536000)

    auth_rate_limit_enabled: bool = True
    auth_login_max_attempts: int = Field(default=10, ge=1, le=1000)
    auth_login_window_seconds: int = Field(default=900, ge=1, le=86400)
    auth_register_max_attempts: int = Field(default=5, ge=1, le=1000)
    auth_register_window_seconds: int = Field(default=3600, ge=1, le=86400)
    auth_refresh_max_attempts: int = Field(default=60, ge=1, le=10000)
    auth_refresh_window_seconds: int = Field(default=300, ge=1, le=86400)

    # TMDB integration. The API key is optional for Phases 0-2 and for local
    # development without catalog sync; sync reports a clear "not configured"
    # result when it is absent.
    tmdb_api_key: SecretStr | None = None
    tmdb_base_url: str = "https://api.themoviedb.org/3"
    tmdb_image_base_url: str = "https://image.tmdb.org/t/p"
    tmdb_timeout_seconds: float = Field(default=10.0, gt=0, le=60)
    tmdb_max_retries: int = Field(default=3, ge=0, le=10)
    tmdb_retry_backoff_seconds: float = Field(default=0.5, ge=0, le=30)
    tmdb_min_request_interval_seconds: float = Field(default=0.05, ge=0, le=10)
    tmdb_sync_pages: int = Field(default=1, ge=1, le=20)

    # Phase 6 streaming availability. Deep links and subtitle source URLs are
    # only accepted from explicitly allowlisted HTTPS hosts; everything else
    # is dropped (default deny). Watch party access requires both the database
    # policy flag and this server-side agreement allowlist.
    streaming_regions: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["US"])
    streaming_allowed_deep_link_hosts: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["www.themoviedb.org"]
    )
    streaming_allowed_subtitle_hosts: Annotated[list[str], NoDecode] = Field(default_factory=list)
    streaming_watch_party_allowed_slugs: Annotated[list[str], NoDecode] = Field(
        default_factory=list
    )

    @field_validator("tmdb_api_key", mode="before")
    @classmethod
    def _normalize_tmdb_api_key(cls, value: object) -> object:
        if isinstance(value, SecretStr):
            return value if value.get_secret_value().strip() else None
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    @field_validator("tmdb_base_url", "tmdb_image_base_url")
    @classmethod
    def _validate_tmdb_url(cls, value: str) -> str:
        stripped = value.strip().rstrip("/")
        parsed = urlsplit(stripped)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("TMDB URLs must use http or https with a host")
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("TMDB URLs must not include credentials, query, or fragment")
        return stripped

    @field_validator("cors_allowed_origins", "allowed_hosts", mode="before")
    @classmethod
    def _split_comma_separated(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @field_validator(
        "streaming_regions",
        "streaming_allowed_deep_link_hosts",
        "streaming_allowed_subtitle_hosts",
        "streaming_watch_party_allowed_slugs",
        mode="before",
    )
    @classmethod
    def _split_streaming_lists(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @field_validator("streaming_regions")
    @classmethod
    def _validate_streaming_regions(cls, value: list[str]) -> list[str]:
        if not value:
            raise ValueError("STREAMING_REGIONS must list at least one ISO 3166-1 alpha-2 code")
        normalized: list[str] = []
        for item in value:
            candidate = item.strip().upper()
            if not re.fullmatch(r"[A-Z]{2}", candidate):
                raise ValueError(
                    "STREAMING_REGIONS must contain uppercase ISO 3166-1 alpha-2 codes"
                )
            if candidate not in normalized:
                normalized.append(candidate)
        return normalized

    @field_validator("streaming_allowed_deep_link_hosts", "streaming_allowed_subtitle_hosts")
    @classmethod
    def _validate_streaming_hosts(cls, value: list[str]) -> list[str]:
        normalized: list[str] = []
        for item in value:
            candidate = item.strip().lower().rstrip(".")
            if not _HOSTNAME.fullmatch(candidate) or len(candidate) > 253:
                raise ValueError(
                    "Streaming host allowlists must contain bare hostnames without schemes"
                )
            if candidate not in normalized:
                normalized.append(candidate)
        return normalized

    @field_validator("streaming_watch_party_allowed_slugs")
    @classmethod
    def _validate_streaming_slugs(cls, value: list[str]) -> list[str]:
        normalized: list[str] = []
        for item in value:
            candidate = item.strip().lower()
            if not _PROVIDER_SLUG.fullmatch(candidate):
                raise ValueError(
                    "STREAMING_WATCH_PARTY_ALLOWED_SLUGS must contain lowercase provider slugs"
                )
            if candidate not in normalized:
                normalized.append(candidate)
        return normalized

    @field_validator("log_level", mode="before")
    @classmethod
    def _normalize_log_level(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value

    @field_validator("database_url")
    @classmethod
    def _validate_database_url(cls, value: str) -> str:
        url = make_url(value)
        if url.drivername != "postgresql+asyncpg":
            raise ValueError("DATABASE_URL must use the postgresql+asyncpg driver")
        if not url.host or not url.database:
            raise ValueError("DATABASE_URL must include a host and database name")
        return value

    @field_validator("redis_url", "celery_broker_url", "celery_result_backend")
    @classmethod
    def _validate_redis_url(cls, value: str) -> str:
        parsed = urlsplit(value)
        if parsed.scheme not in {"redis", "rediss"} or not parsed.hostname:
            raise ValueError("Redis URLs must use redis:// or rediss:// with a host")
        return value

    @field_validator("jwt_secret")
    @classmethod
    def _validate_jwt_secret(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < 32:
            raise ValueError("JWT_SECRET must be at least 32 characters")
        return value

    @model_validator(mode="after")
    def _validate_production_safety(self) -> Settings:
        if "*" in self.cors_allowed_origins:
            raise ValueError("CORS_ALLOWED_ORIGINS must list explicit origins, not '*'")
        if self.app_env is AppEnvironment.PRODUCTION and (
            not self.allowed_hosts or "*" in self.allowed_hosts
        ):
            raise ValueError("ALLOWED_HOSTS must be explicit in production")
        return self

    @property
    def docs_enabled(self) -> bool:
        return self.app_env is not AppEnvironment.PRODUCTION

    @property
    def is_production(self) -> bool:
        return self.app_env is AppEnvironment.PRODUCTION

    @property
    def tmdb_configured(self) -> bool:
        return self.tmdb_api_key is not None

    @property
    def default_streaming_region(self) -> str:
        return self.streaming_regions[0]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
