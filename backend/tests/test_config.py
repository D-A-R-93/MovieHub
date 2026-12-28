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
