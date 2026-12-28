from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from app.core.config import AppEnvironment, Settings


def test_settings_parse_comma_separated_lists_and_log_level(
    valid_settings_kwargs: dict[str, Any],
) -> None:
    kwargs = {
        **valid_settings_kwargs,
        "log_level": "debug",
        "cors_allowed_origins": "http://localhost:8080, https://app.example.com",
        "allowed_hosts": "localhost, backend",
    }
    settings = Settings(**kwargs)

    assert settings.log_level == "DEBUG"
    assert settings.cors_allowed_origins == [
        "http://localhost:8080",
        "https://app.example.com",
    ]
    assert settings.allowed_hosts == ["localhost", "backend"]
    assert settings.docs_enabled is True


def test_settings_load_lists_and_blank_values_from_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("LOG_LEVEL", "debug")
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://moviehub:pw@postgres:5432/moviehub")
    monkeypatch.setenv("REDIS_URL", "redis://redis:6379/0")
    monkeypatch.setenv("CELERY_BROKER_URL", "redis://redis:6379/1")
    monkeypatch.setenv("CELERY_RESULT_BACKEND", "redis://redis:6379/2")
    monkeypatch.setenv("JWT_SECRET", "env-test-jwt-secret-0123456789abcdef")
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "")
    monkeypatch.setenv("ALLOWED_HOSTS", "localhost, backend ,nginx")

    settings = Settings()

    assert settings.log_level == "DEBUG"
    assert settings.cors_allowed_origins == []
    assert settings.allowed_hosts == ["localhost", "backend", "nginx"]

    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "http://localhost:8080,https://app.example.com")
    parsed = Settings()
    assert parsed.cors_allowed_origins == [
        "http://localhost:8080",
        "https://app.example.com",
    ]


def test_production_disables_docs(valid_settings_kwargs: dict[str, Any]) -> None:
    settings = Settings(**{**valid_settings_kwargs, "app_env": "production"})

    assert settings.app_env is AppEnvironment.PRODUCTION
    assert settings.is_production is True
    assert settings.docs_enabled is False


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("allowed_hosts", ["*"]),
        ("allowed_hosts", []),
    ],
)
def test_production_rejects_unsafe_host_configuration(
    valid_settings_kwargs: dict[str, Any],
    field: str,
    value: list[str],
) -> None:
    kwargs = {**valid_settings_kwargs, "app_env": "production", field: value}

    with pytest.raises(ValidationError, match="ALLOWED_HOSTS"):
        Settings(**kwargs)


def test_wildcard_cors_is_rejected_in_every_environment(
    valid_settings_kwargs: dict[str, Any],
) -> None:
    with pytest.raises(ValidationError, match="CORS_ALLOWED_ORIGINS"):
        Settings(**{**valid_settings_kwargs, "cors_allowed_origins": ["*"]})


def test_short_jwt_secret_is_rejected(valid_settings_kwargs: dict[str, Any]) -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        Settings(**{**valid_settings_kwargs, "jwt_secret": "too-short"})


@pytest.mark.parametrize(
    "database_url",
    [
        "sqlite+aiosqlite:///./moviehub.db",
        "postgresql://moviehub:secret@db:5432/moviehub",
        "postgresql+asyncpg://db:5432/",
    ],
)
def test_database_url_requires_asyncpg_host_and_name(
    valid_settings_kwargs: dict[str, Any],
    database_url: str,
) -> None:
    with pytest.raises(ValidationError, match="DATABASE_URL"):
        Settings(**{**valid_settings_kwargs, "database_url": database_url})


@pytest.mark.parametrize("field", ["redis_url", "celery_broker_url", "celery_result_backend"])
def test_redis_urls_require_redis_scheme(
    valid_settings_kwargs: dict[str, Any],
    field: str,
) -> None:
    with pytest.raises(ValidationError, match="Redis"):
        Settings(**{**valid_settings_kwargs, field: "http://redis:6379/0"})


def test_auth_token_and_rate_limit_defaults_and_bounds(
    valid_settings_kwargs: dict[str, Any],
) -> None:
    settings = Settings(**valid_settings_kwargs)
    assert settings.access_token_ttl_seconds == 900
    assert settings.refresh_token_ttl_seconds == 2592000
    assert settings.auth_rate_limit_enabled is True
    assert settings.auth_login_max_attempts == 10
    assert settings.auth_login_window_seconds == 900
    assert settings.auth_register_max_attempts == 5
    assert settings.auth_register_window_seconds == 3600
    assert settings.auth_refresh_max_attempts == 60
    assert settings.auth_refresh_window_seconds == 300

    overridden = Settings(
        **{
            **valid_settings_kwargs,
            "access_token_ttl_seconds": 60,
            "refresh_token_ttl_seconds": 300,
            "auth_rate_limit_enabled": False,
            "auth_login_max_attempts": 1,
            "auth_login_window_seconds": 60,
            "auth_register_max_attempts": 1,
            "auth_register_window_seconds": 60,
            "auth_refresh_max_attempts": 1,
            "auth_refresh_window_seconds": 60,
        }
    )
    assert overridden.access_token_ttl_seconds == 60
    assert overridden.refresh_token_ttl_seconds == 300
    assert overridden.auth_rate_limit_enabled is False

    invalid_overrides: list[dict[str, Any]] = [
        {"access_token_ttl_seconds": 59},
        {"access_token_ttl_seconds": 86401},
        {"refresh_token_ttl_seconds": 299},
        {"refresh_token_ttl_seconds": 31536001},
        {"auth_login_max_attempts": 0},
        {"auth_register_window_seconds": 0},
        {"auth_refresh_max_attempts": 0},
    ]
    for invalid in invalid_overrides:
        with pytest.raises(ValidationError):
            Settings(**{**valid_settings_kwargs, **invalid})


def test_tmdb_settings_defaults_and_blank_key_normalization(
    valid_settings_kwargs: dict[str, Any],
) -> None:
    settings = Settings(**valid_settings_kwargs)
    assert settings.tmdb_api_key is None
    assert settings.tmdb_configured is False
    assert settings.tmdb_base_url == "https://api.themoviedb.org/3"
    assert settings.tmdb_image_base_url == "https://image.tmdb.org/t/p"
    assert settings.tmdb_timeout_seconds == 10.0
    assert settings.tmdb_max_retries == 3
    assert settings.tmdb_retry_backoff_seconds == 0.5
    assert settings.tmdb_min_request_interval_seconds == 0.05
    assert settings.tmdb_sync_pages == 1

    blank = Settings(**{**valid_settings_kwargs, "tmdb_api_key": "   "})
    assert blank.tmdb_api_key is None
    assert blank.tmdb_configured is False

    configured = Settings(**{**valid_settings_kwargs, "tmdb_api_key": "  secret-key  "})
    assert configured.tmdb_api_key is not None
    assert configured.tmdb_api_key.get_secret_value() == "secret-key"
    assert configured.tmdb_configured is True
    assert "secret-key" not in repr(configured)


@pytest.mark.parametrize("field", ["tmdb_base_url", "tmdb_image_base_url"])
def test_tmdb_urls_are_trimmed_and_validated(
    valid_settings_kwargs: dict[str, Any],
    field: str,
) -> None:
    normalized = Settings(**{**valid_settings_kwargs, field: "https://api.themoviedb.org/3/"})
    assert getattr(normalized, field) == "https://api.themoviedb.org/3"

    for invalid in (
        "ftp://api.themoviedb.org/3",
        "https://",
        "https://user:pass@api.themoviedb.org/3",
        "https://api.themoviedb.org/3?key=1",
        "https://api.themoviedb.org/3#fragment",
    ):
        with pytest.raises(ValidationError, match="TMDB URLs"):
            Settings(**{**valid_settings_kwargs, field: invalid})


@pytest.mark.parametrize(
    "override",
    [
        {"tmdb_timeout_seconds": 0},
        {"tmdb_timeout_seconds": 61},
        {"tmdb_max_retries": -1},
        {"tmdb_max_retries": 11},
        {"tmdb_retry_backoff_seconds": -1},
        {"tmdb_retry_backoff_seconds": 31},
        {"tmdb_min_request_interval_seconds": -1},
        {"tmdb_min_request_interval_seconds": 11},
        {"tmdb_sync_pages": 0},
        {"tmdb_sync_pages": 21},
    ],
)
def test_tmdb_settings_bounds_are_enforced(
    valid_settings_kwargs: dict[str, Any],
    override: dict[str, Any],
) -> None:
    with pytest.raises(ValidationError):
        Settings(**{**valid_settings_kwargs, **override})
