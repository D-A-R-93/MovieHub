from __future__ import annotations

import os
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import AppEnvironment, Settings
from app.main import create_app

BACKEND_ROOT = Path(__file__).resolve().parents[2]

_INTEGRATION_TABLES = (
    "audit_logs",
    "auth_sessions",
    "catalog_sync_runs",
    "credits",
    "episode_translations",
    "episodes",
    "genre_translations",
    "genres",
    "movies",
    "people",
    "person_translations",
    "season_translations",
    "seasons",
    "streaming_providers",
    "streaming_sources",
    "subtitles",
    "title_external_ids",
    "title_external_ratings",
    "title_genres",
    "title_translations",
    "title_videos",
    "titles",
    "tv_shows",
    "user_favorite_genres",
    "user_favorite_people",
    "user_favorites",
    "user_identities",
    "user_preferences",
    "user_profiles",
    "users",
)


def require_integration_settings() -> Settings:
    test_database_url = os.environ.get("TEST_DATABASE_URL")
    test_redis_url = os.environ.get("TEST_REDIS_URL")
    if not test_database_url or not test_redis_url:
        pytest.skip("TEST_DATABASE_URL and TEST_REDIS_URL are provided by Compose")

    database = make_url(test_database_url)
    if not database.database or not database.database.endswith("_test"):
        pytest.fail("Integration tests must target a database whose name ends in _test")

    redis_path = test_redis_url.rsplit("/", maxsplit=1)[-1]
    if redis_path != "15":
        pytest.fail("Integration tests must target Redis logical database 15")

    base = Settings()
    return base.model_copy(
        update={
            "app_env": AppEnvironment.TEST,
            "database_url": test_database_url,
            "redis_url": test_redis_url,
        }
    )


def run_alembic(database_url: str, action: str, revision: str) -> None:
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_ROOT / "migrations"))
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    if action == "upgrade":
        command.upgrade(config, revision)
    elif action == "downgrade":
        command.downgrade(config, revision)
    else:
        raise ValueError(f"Unsupported Alembic action: {action}")


@pytest.fixture(scope="session")
def integration_settings() -> Settings:
    return require_integration_settings()


@pytest.fixture(scope="session", autouse=True)
def migrated_database(integration_settings: Settings) -> None:
    run_alembic(integration_settings.database_url, "upgrade", "head")


async def reset_integration_state(settings: Settings) -> None:
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    try:
        async with engine.begin() as connection:
            await connection.execute(
                text(f"TRUNCATE TABLE {', '.join(_INTEGRATION_TABLES)} RESTART IDENTITY CASCADE")
            )
    finally:
        await engine.dispose()

    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        await redis.flushdb()
    finally:
        await redis.aclose()


@pytest.fixture(autouse=True)
async def clean_integration_state(integration_settings: Settings) -> AsyncIterator[None]:
    yield
    await reset_integration_state(integration_settings)


@pytest.fixture
def auth_settings(integration_settings: Settings) -> Settings:
    """Integration settings with rate limiting off unless a test opts in."""

    return integration_settings.model_copy(update={"auth_rate_limit_enabled": False})


@pytest.fixture
def api_client(auth_settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(auth_settings)) as client:
        yield client
