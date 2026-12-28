from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.dependencies import get_readiness_service
from app.services.readiness import ReadinessService


async def _ok() -> None:
    return None


async def _fail() -> None:
    raise ConnectionError("dependency is down")


async def _slow() -> None:
    await asyncio.sleep(0.2)


def _override_readiness(app: FastAPI, checks: dict[str, Callable[[], Awaitable[object]]]) -> None:
    service = ReadinessService(checks=checks, timeout_seconds=0.05)
    app.dependency_overrides[get_readiness_service] = lambda: service


def test_liveness_has_no_dependency_state(client: TestClient) -> None:
    response = client.get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-request-id"]


def test_readiness_reports_ready_when_all_checks_pass(
    app: FastAPI,
    client: TestClient,
) -> None:
    _override_readiness(app, {"database": _ok, "redis": _ok})

    response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "checks": {"database": "ok", "redis": "ok"},
    }
    assert response.headers["cache-control"] == "no-store"


def test_readiness_is_503_when_database_fails(app: FastAPI, client: TestClient) -> None:
    _override_readiness(app, {"database": _fail, "redis": _ok})

    response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "checks": {"database": "unavailable", "redis": "ok"},
    }


def test_readiness_is_503_when_redis_fails(app: FastAPI, client: TestClient) -> None:
    _override_readiness(app, {"database": _ok, "redis": _fail})

    response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json()["checks"] == {"database": "ok", "redis": "unavailable"}


def test_readiness_times_out_slow_checks(app: FastAPI, client: TestClient) -> None:
    _override_readiness(app, {"database": _slow, "redis": _ok})

    response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json()["checks"] == {"database": "unavailable", "redis": "ok"}


def test_readiness_failure_does_not_leak_exception_details(
    app: FastAPI,
    client: TestClient,
) -> None:
    _override_readiness(app, {"database": _fail, "redis": _ok})

    response = client.get("/health/ready")

    assert response.status_code == 503
    assert "dependency is down" not in response.text
    assert "ConnectionError" not in response.text
