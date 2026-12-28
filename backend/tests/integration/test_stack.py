from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url

from app.core.config import AppEnvironment, Settings
from app.main import create_app

pytestmark = pytest.mark.integration


def _integration_settings() -> Settings:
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


def test_real_readiness_checks_postgres_and_redis() -> None:
    settings = _integration_settings()

    with TestClient(create_app(settings)) as client:
        response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "checks": {"database": "ok", "redis": "ok"},
    }


def test_worker_completes_ping_task() -> None:
    _integration_settings()
    from app.worker.tasks import ping

    result = ping.delay().get(timeout=15)

    assert result == {"status": "pong"}
