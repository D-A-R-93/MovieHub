from __future__ import annotations

import os
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

# Safe defaults let unit tests import entrypoints without a running stack. Integration
# tests read TEST_* from Compose and never rely on these values.
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("LOG_LEVEL", "WARNING")
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+asyncpg://moviehub:unit-test@127.0.0.1:5432/moviehub_test",
)
os.environ.setdefault("REDIS_URL", "redis://127.0.0.1:6379/15")
os.environ.setdefault("CELERY_BROKER_URL", "redis://127.0.0.1:6379/1")
os.environ.setdefault("CELERY_RESULT_BACKEND", "redis://127.0.0.1:6379/2")
os.environ.setdefault("JWT_SECRET", "unit-test-jwt-secret-0123456789abcdef")

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def valid_settings_kwargs() -> dict[str, Any]:
    return {
        "app_env": "test",
        "log_level": "WARNING",
        "database_url": "postgresql+asyncpg://moviehub:unit-test@db:5432/moviehub_test",
        "redis_url": "redis://redis:6379/15",
        "celery_broker_url": "redis://redis:6379/1",
        "celery_result_backend": "redis://redis:6379/2",
        "jwt_secret": "unit-test-jwt-secret-0123456789abcdef",
        "cors_allowed_origins": [],
        "allowed_hosts": ["testserver"],
        # Do not inherit a developer's local TMDB_API_KEY from the Compose
        # environment; tests that exercise provider configuration pass it
        # explicitly.
        "tmdb_api_key": None,
    }


@pytest.fixture
def unit_settings(valid_settings_kwargs: dict[str, Any]) -> Settings:
    return Settings(**valid_settings_kwargs)


@pytest.fixture
def app(unit_settings: Settings) -> Iterator[FastAPI]:
    yield create_app(unit_settings)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client
