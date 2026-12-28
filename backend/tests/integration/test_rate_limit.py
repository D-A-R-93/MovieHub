from __future__ import annotations

import string

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from tests.integration.helpers import (
    csrf_headers,
    fetch_all,
    fetch_csrf,
    login_user,
    redis_keys_with_ttl,
    register_user,
)

pytestmark = pytest.mark.integration

_HEX_DIGITS = set(string.hexdigits.lower())


def _rate_limited_settings(auth_settings: Settings, **overrides: int) -> Settings:
    return auth_settings.model_copy(
        update={
            "auth_rate_limit_enabled": True,
            **overrides,
        }
    )


def _assert_key_suffix_is_digest(key: str, forbidden_fragments: tuple[str, ...]) -> None:
    suffix = key.rsplit(":", maxsplit=1)[-1]
    assert len(suffix) == 64
    assert set(suffix.lower()) <= _HEX_DIGITS
    lowered_key = key.lower()
    for fragment in forbidden_fragments:
        assert fragment.lower() not in lowered_key


def test_register_rate_limit_returns_429_with_retry_after_and_hashed_key(
    auth_settings: Settings,
) -> None:
    settings = _rate_limited_settings(
        auth_settings,
        auth_register_max_attempts=2,
        auth_register_window_seconds=120,
    )
    ip_address = "203.0.113.10"
    headers = {"X-Real-IP": ip_address}

    with TestClient(create_app(settings)) as client:
        first = register_user(
            client,
            username="rate1",
            email="rate1@example.com",
            headers=headers,
        )
        assert first.status_code == 201
        second = register_user(
            client,
            username="rate2",
            email="rate2@example.com",
            headers=headers,
        )
        assert second.status_code == 201
        limited = register_user(
            client,
            username="rate3",
            email="rate3@example.com",
            headers=headers,
        )

    assert limited.status_code == 429
    error = limited.json()["error"]
    assert error["code"] == "rate_limited"
    assert error["request_id"] == limited.headers["x-request-id"]
    assert limited.headers["cache-control"] == "no-store"
    retry_after = int(limited.headers["retry-after"])
    assert 1 <= retry_after <= 120
    usernames = [
        row["username"]
        for row in fetch_all(
            settings.database_url,
            "SELECT username FROM users ORDER BY username",
        )
    ]
    assert usernames == ["rate1", "rate2"]

    keys = redis_keys_with_ttl(
        settings.redis_url,
        "mh:v1:auth:ratelimit:register:*",
    )
    assert len(keys) == 1
    key, ttl = keys[0]
    _assert_key_suffix_is_digest(key, (ip_address, "203.0.113"))
    assert 0 < ttl <= 120


def test_login_identifier_rate_limit_applies_across_ip_addresses(
    auth_settings: Settings,
) -> None:
    settings = _rate_limited_settings(
        auth_settings,
        auth_login_max_attempts=2,
        auth_login_window_seconds=120,
    )
    identifier = "Victim@Example.com"
    attempted_ips = ("203.0.113.20", "203.0.113.21")

    with TestClient(create_app(settings)) as client:
        for ip_address in attempted_ips:
            response = login_user(
                client,
                identifier=identifier,
                password="WrongHorse9!",
                headers={"X-Real-IP": ip_address},
            )
            assert response.status_code == 401
            assert response.json()["error"]["code"] == "invalid_credentials"
        limited = login_user(
            client,
            identifier=identifier,
            password="WrongHorse9!",
            headers={"X-Real-IP": "203.0.113.22"},
        )

    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "rate_limited"
    assert int(limited.headers["retry-after"]) >= 1

    failed_audits = fetch_all(
        settings.database_url,
        "SELECT id FROM audit_logs WHERE action = 'auth.login_failed'",
    )
    assert len(failed_audits) == 2

    identifier_keys = redis_keys_with_ttl(
        settings.redis_url,
        "mh:v1:auth:ratelimit:login-identifier:*",
    )
    assert len(identifier_keys) == 1
    _assert_key_suffix_is_digest(
        identifier_keys[0][0],
        (identifier, "victim", "example.com"),
    )
    all_keys = redis_keys_with_ttl(settings.redis_url, "mh:v1:auth:ratelimit:*")
    for key, ttl in all_keys:
        assert "203.0.113" not in key
        assert "victim" not in key.lower()
        assert ttl > 0


def test_refresh_rate_limit_by_ip_address(auth_settings: Settings) -> None:
    settings = _rate_limited_settings(
        auth_settings,
        auth_refresh_max_attempts=2,
        auth_refresh_window_seconds=120,
    )
    ip_address = "203.0.113.30"
    headers = {"X-Real-IP": ip_address}

    with TestClient(create_app(settings)) as client:
        for _ in range(2):
            token = fetch_csrf(client, headers)
            response = client.post(
                "/api/v1/auth/refresh",
                headers=csrf_headers(token, headers),
            )
            assert response.status_code == 401
            assert response.json()["error"]["code"] == "invalid_refresh_token"
        token = fetch_csrf(client, headers)
        limited = client.post(
            "/api/v1/auth/refresh",
            headers=csrf_headers(token, headers),
        )

    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "rate_limited"
    assert int(limited.headers["retry-after"]) >= 1
    keys = redis_keys_with_ttl(
        settings.redis_url,
        "mh:v1:auth:ratelimit:refresh:*",
    )
    assert len(keys) == 1
    _assert_key_suffix_is_digest(keys[0][0], (ip_address,))
