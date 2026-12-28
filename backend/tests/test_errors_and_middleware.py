from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Query
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_not_found_uses_error_envelope_and_echoes_request_id(client: TestClient) -> None:
    response = client.get(
        "/api/v1/does-not-exist",
        headers={"X-Request-ID": "request-123"},
    )

    assert response.status_code == 404
    assert response.headers["x-request-id"] == "request-123"
    assert response.json() == {
        "error": {
            "code": "not_found",
            "message": "Not Found",
            "request_id": "request-123",
        }
    }


def test_invalid_request_id_is_replaced(client: TestClient) -> None:
    response = client.get(
        "/health/live",
        headers={"X-Request-ID": "invalid id with spaces"},
    )

    request_id = response.headers["x-request-id"]
    assert request_id != "invalid id with spaces"
    assert len(request_id) == 32
    assert request_id.isalnum()


def test_validation_errors_are_structured_without_echoing_input(
    app: FastAPI,
    client: TestClient,
) -> None:
    @app.get("/api/v1/_test/validation")
    async def validation_target(q: str = Query(min_length=3)) -> dict[str, str]:
        return {"q": q}

    secret_input = "x"
    response = client.get(
        "/api/v1/_test/validation",
        params={"q": secret_input},
        headers={"X-Request-ID": "validation-request"},
    )

    assert response.status_code == 422
    payload = response.json()["error"]
    assert payload["code"] == "validation_error"
    assert payload["request_id"] == "validation-request"
    assert payload["details"] == [
        {
            "location": "query.q",
            "message": "String should have at least 3 characters",
            "type": "string_too_short",
        }
    ]
    assert secret_input not in str(payload["details"])


def test_unexpected_errors_are_sanitized(app: FastAPI) -> None:
    @app.get("/api/v1/_test/crash")
    async def crash() -> None:
        raise RuntimeError("sensitive internal detail")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get(
            "/api/v1/_test/crash",
            headers={"X-Request-ID": "crash-request"},
        )

    assert response.status_code == 500
    assert response.headers["x-request-id"] == "crash-request"
    assert response.json() == {
        "error": {
            "code": "internal_error",
            "message": "An unexpected error occurred.",
            "request_id": "crash-request",
        }
    }
    assert "sensitive internal detail" not in response.text
    assert "RuntimeError" not in response.text


def test_disallowed_host_is_rejected_with_envelope(client: TestClient) -> None:
    response = client.get(
        "/health/live",
        headers={"Host": "evil.example", "X-Request-ID": "host-request"},
    )

    assert response.status_code == 400
    assert response.headers["x-request-id"] == "host-request"
    assert response.json()["error"] == {
        "code": "invalid_host",
        "message": "Host header is not allowed.",
        "request_id": "host-request",
    }


def test_production_disables_api_docs(valid_settings_kwargs: dict[str, Any]) -> None:
    settings = Settings(**{**valid_settings_kwargs, "app_env": "production"})

    with TestClient(create_app(settings)) as client:
        docs = client.get("/api/docs")
        schema = client.get("/api/openapi.json")

    assert docs.status_code == 404
    assert schema.status_code == 404


def test_openapi_and_docs_are_available_outside_production(client: TestClient) -> None:
    docs = client.get("/api/docs")
    schema = client.get("/api/openapi.json")

    assert docs.status_code == 200
    assert docs.headers["content-type"].startswith("text/html")
    assert schema.status_code == 200
    assert "/health/ready" in schema.json()["paths"]
