from __future__ import annotations

import hashlib
import json
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.time import utcnow
from app.modules.auth.security import create_access_token, decode_access_token
from tests.integration.helpers import (
    DEFAULT_PASSWORD,
    auth_tokens,
    csrf_headers,
    execute_sql,
    fetch_all,
    fetch_csrf,
    login_user,
    register_user,
    set_cookie_headers,
)

pytestmark = pytest.mark.integration


def _metadata(value: Any) -> dict[str, Any]:
    if isinstance(value, str):
        parsed: dict[str, Any] = json.loads(value)
        return parsed
    assert isinstance(value, dict)
    return value


def _cookie_header(response: Any, name: str) -> str:
    for header in set_cookie_headers(response):
        if header.startswith(f"{name}="):
            return header
    raise AssertionError(f"Missing Set-Cookie header for {name}: {set_cookie_headers(response)}")


def test_register_creates_account_session_and_audit(
    api_client: TestClient,
    auth_settings: Settings,
) -> None:
    database_url = auth_settings.database_url
    csrf_response = api_client.get("/api/v1/auth/csrf")
    assert csrf_response.status_code == 200
    assert csrf_response.headers["cache-control"] == "no-store"
    csrf_token = csrf_response.json()["csrf_token"]
    assert csrf_response.cookies["mh_csrf"] == csrf_token

    payload = {
        "username": "Alice_01",
        "email": "Alice@Example.COM",
        "password": DEFAULT_PASSWORD,
        "display_name": "Alice",
        "locale": "en",
    }
    missing_csrf = api_client.post("/api/v1/auth/register", json=payload)
    assert missing_csrf.status_code == 403
    assert missing_csrf.json()["error"]["code"] == "csrf_failed"
    assert fetch_all(database_url, "SELECT id FROM users") == []

    register_response = api_client.post(
        "/api/v1/auth/register",
        json=payload,
        headers={"X-Real-IP": "198.51.100.77", "X-CSRF-Token": csrf_token},
    )
    assert register_response.status_code == 201, register_response.text
    assert register_response.headers["cache-control"] == "no-store"
    body = register_response.json()
    assert set(body) == {"user", "csrf_token"}
    user_body = body["user"]
    assert user_body["username"] == "alice_01"
    assert user_body["email"] == "alice@example.com"
    assert user_body["role"] == "user"
    assert user_body["status"] == "active"
    assert user_body["email_verified_at"] is None
    assert user_body["last_login_at"] is not None
    assert user_body["profile"]["display_name"] == "Alice"
    assert user_body["profile"]["locale"] == "en"
    assert user_body["profile"]["profile_visibility"] == "public"
    assert user_body["preferences"]["preferred_locale"] == "en"
    assert user_body["preferences"]["spoiler_level"] == "moderate"
    assert user_body["preferences"]["preferred_region"] is None
    assert user_body["preferences"]["autoplay_trailers"] is False
    assert user_body["preferences"]["reduced_motion"] is False
    assert user_body["preferences"]["recommendation_enabled"] is True
    assert DEFAULT_PASSWORD not in register_response.text
    assert "password_hash" not in register_response.text

    access_token, refresh_token, csrf_cookie = auth_tokens(register_response)
    assert body["csrf_token"] == csrf_cookie
    access_cookie = _cookie_header(register_response, "mh_access")
    refresh_cookie = _cookie_header(register_response, "mh_refresh")
    csrf_set_cookie = _cookie_header(register_response, "mh_csrf")
    assert "HttpOnly" in access_cookie
    assert "Path=/" in access_cookie
    assert "SameSite=lax" in access_cookie
    assert "Max-Age=900" in access_cookie
    assert "Secure" not in access_cookie
    assert "HttpOnly" in refresh_cookie
    assert "Path=/api/v1/auth" in refresh_cookie
    assert "SameSite=lax" in refresh_cookie
    assert "Max-Age=2592000" in refresh_cookie
    assert "HttpOnly" not in csrf_set_cookie
    assert "Path=/" in csrf_set_cookie

    me_response = api_client.get("/api/v1/users/me")
    assert me_response.status_code == 200
    assert me_response.headers["cache-control"] == "no-store"
    assert me_response.json()["id"] == user_body["id"]

    users = fetch_all(
        database_url,
        "SELECT id, username, email, password_hash, role, status, last_login_at, deleted_at "
        "FROM users",
    )
    assert len(users) == 1
    user_row = users[0]
    assert user_row["username"] == "alice_01"
    assert user_row["email"] == "alice@example.com"
    assert user_row["role"] == "user"
    assert user_row["status"] == "active"
    assert user_row["last_login_at"] is not None
    assert user_row["deleted_at"] is None
    assert user_row["password_hash"].startswith("$argon2id$")
    assert DEFAULT_PASSWORD not in user_row["password_hash"]

    profiles = fetch_all(
        database_url,
        "SELECT display_name, bio, avatar_url, banner_url, locale, profile_visibility "
        "FROM user_profiles",
    )
    assert profiles == [
        {
            "display_name": "Alice",
            "bio": None,
            "avatar_url": None,
            "banner_url": None,
            "locale": "en",
            "profile_visibility": "public",
        }
    ]
    preferences = fetch_all(
        database_url,
        "SELECT preferred_locale, preferred_region, spoiler_level, autoplay_trailers, "
        "reduced_motion, recommendation_enabled FROM user_preferences",
    )
    assert preferences == [
        {
            "preferred_locale": "en",
            "preferred_region": None,
            "spoiler_level": "moderate",
            "autoplay_trailers": False,
            "reduced_motion": False,
            "recommendation_enabled": True,
        }
    ]
    identities = fetch_all(
        database_url,
        "SELECT user_id, provider, provider_subject, provider_username FROM user_identities",
    )
    assert len(identities) == 1
    assert identities[0]["user_id"] == user_row["id"]
    assert identities[0]["provider"] == "email"
    assert identities[0]["provider_subject"] == "alice@example.com"
    assert identities[0]["provider_username"] is None

    sessions = fetch_all(
        database_url,
        "SELECT id, refresh_token_hash, ip_hash, user_agent, revoked_at, revoked_reason "
        "FROM auth_sessions",
    )
    assert len(sessions) == 1
    session_row = sessions[0]
    assert (
        session_row["refresh_token_hash"]
        == hashlib.sha256(refresh_token.encode("utf-8")).hexdigest()
    )
    assert refresh_token != session_row["refresh_token_hash"]
    assert session_row["revoked_at"] is None
    assert len(session_row["ip_hash"]) == 64
    assert session_row["ip_hash"] != "198.51.100.77"
    assert session_row["user_agent"] == "testclient"

    audit_rows = fetch_all(
        database_url,
        "SELECT actor_user_id, action, entity_type, entity_id, request_id, ip_hash, metadata "
        "FROM audit_logs",
    )
    assert len(audit_rows) == 1
    audit = audit_rows[0]
    assert audit["actor_user_id"] == user_row["id"]
    assert audit["action"] == "auth.register"
    assert audit["entity_type"] == "user"
    assert audit["entity_id"] == user_row["id"]
    assert audit["request_id"] == register_response.headers["x-request-id"]
    assert audit["ip_hash"] == session_row["ip_hash"]
    assert _metadata(audit["metadata"]) == {}
    assert "198.51.100.77" not in json.dumps(audit, default=str)
    assert DEFAULT_PASSWORD not in json.dumps(audit, default=str)
    assert access_token != session_row["refresh_token_hash"]


def test_register_duplicate_username_or_email_returns_conflict(
    api_client: TestClient,
    auth_settings: Settings,
) -> None:
    first = register_user(
        api_client,
        username="Alice",
        email="Alice@Example.com",
    )
    assert first.status_code == 201

    duplicate_username = register_user(
        api_client,
        username="ALICE",
        email="other@example.com",
    )
    assert duplicate_username.status_code == 409
    assert duplicate_username.json()["error"]["code"] == "username_taken"

    duplicate_email = register_user(
        api_client,
        username="bob",
        email="alice@example.com",
    )
    assert duplicate_email.status_code == 409
    assert duplicate_email.json()["error"]["code"] == "email_taken"

    assert len(fetch_all(auth_settings.database_url, "SELECT id FROM users")) == 1


def test_register_validation_errors_use_envelope_without_echoing_password(
    api_client: TestClient,
    auth_settings: Settings,
) -> None:
    client = api_client
    cases: list[tuple[dict[str, Any], str]] = [
        (
            {"username": "ab", "email": "a@example.com", "password": "Se7en!!"},
            "Se7en!!",
        ),
        (
            {"username": "bad-name", "email": "a@example.com", "password": "Se7en!!"},
            "Se7en!!",
        ),
        (
            {"username": "alice", "email": "not-an-email", "password": "Se7en!!"},
            "Se7en!!",
        ),
        (
            {"username": "alice", "email": "a@example.com", "password": "Se7en!!"},
            "Se7en!!",
        ),
        (
            {"username": "alice", "email": "a@example.com", "password": "        "},
            "        ",
        ),
        (
            {
                "username": "alice",
                "email": "a@example.com",
                "password": DEFAULT_PASSWORD,
                "role": "admin",
            },
            DEFAULT_PASSWORD,
        ),
    ]
    for payload, secret_fragment in cases:
        token = fetch_csrf(client)
        response = client.post(
            "/api/v1/auth/register",
            json=payload,
            headers=csrf_headers(token),
        )
        assert response.status_code == 422, payload
        error = response.json()["error"]
        assert error["code"] == "validation_error"
        assert error["request_id"] == response.headers["x-request-id"]
        assert secret_fragment not in response.text

    assert fetch_all(auth_settings.database_url, "SELECT id FROM users") == []


def test_login_by_username_or_email_is_case_insensitive(
    api_client: TestClient,
    auth_settings: Settings,
) -> None:
    client = api_client
    database_url = auth_settings.database_url
    registered = register_user(
        client,
        username="Alice",
        email="Alice@Example.com",
    )
    assert registered.status_code == 201
    user_id = registered.json()["user"]["id"]
    first_access, first_refresh, _ = auth_tokens(registered)

    client.cookies.clear()
    by_username = login_user(client, identifier="  ALICE  ", password=DEFAULT_PASSWORD)
    assert by_username.status_code == 200, by_username.text
    assert by_username.json()["user"]["username"] == "alice"
    second_access, second_refresh, _ = auth_tokens(by_username)
    assert second_access != first_access
    assert second_refresh != first_refresh

    client.cookies.clear()
    by_email = login_user(
        client,
        identifier="ALICE@EXAMPLE.COM",
        password=DEFAULT_PASSWORD,
    )
    assert by_email.status_code == 200

    client.cookies.clear()
    wrong_password = login_user(client, identifier="alice", password="WrongHorse9!")
    assert wrong_password.status_code == 401
    assert wrong_password.json()["error"]["code"] == "invalid_credentials"
    assert len(wrong_password.cookies) == 0

    unknown_user = login_user(client, identifier="ghost", password="WrongHorse9!")
    assert unknown_user.status_code == 401
    assert unknown_user.json()["error"]["code"] == "invalid_credentials"
    assert unknown_user.json()["error"]["message"] == wrong_password.json()["error"]["message"]
    assert len(unknown_user.cookies) == 0

    sessions = fetch_all(
        database_url,
        "SELECT id, user_id, revoked_at FROM auth_sessions ORDER BY created_at",
    )
    assert len(sessions) == 3
    assert all(row["user_id"] == user_id for row in sessions)
    assert all(row["revoked_at"] is None for row in sessions)

    audits = fetch_all(
        database_url,
        "SELECT action, actor_user_id, metadata FROM audit_logs ORDER BY created_at",
    )
    failed = [row for row in audits if row["action"] == "auth.login_failed"]
    assert len(failed) == 2
    for row in failed:
        assert row["actor_user_id"] is None
        assert _metadata(row["metadata"]) == {"reason": "invalid_credentials"}
    assert "alice@example.com" not in json.dumps(audits, default=str)
    assert len([row for row in audits if row["action"] == "auth.login"]) == 2


def test_suspended_user_cannot_login_and_gets_generic_error(
    api_client: TestClient,
    auth_settings: Settings,
) -> None:
    database_url = auth_settings.database_url
    registered = register_user(api_client)
    assert registered.status_code == 201
    user_id = registered.json()["user"]["id"]
    execute_sql(
        database_url,
        "UPDATE users SET status = 'suspended' WHERE id = :id",
        {"id": user_id},
    )

    api_client.cookies.clear()
    response = login_user(api_client, identifier="alice", password=DEFAULT_PASSWORD)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_credentials"
    sessions = fetch_all(database_url, "SELECT id FROM auth_sessions")
    assert len(sessions) == 1
    failed = fetch_all(
        database_url,
        "SELECT action, metadata FROM audit_logs WHERE action = 'auth.login_failed'",
    )
    assert len(failed) == 1


def test_refresh_rotates_tokens_and_reuse_revokes_all_sessions(
    api_client: TestClient,
    auth_settings: Settings,
) -> None:
    client = api_client
    database_url = auth_settings.database_url
    registered = register_user(client)
    assert registered.status_code == 201
    first_access, first_refresh, first_csrf = auth_tokens(registered)
    user_id = registered.json()["user"]["id"]

    missing_header = client.post("/api/v1/auth/refresh")
    assert missing_header.status_code == 403
    assert missing_header.json()["error"]["code"] == "csrf_failed"
    wrong_header = client.post(
        "/api/v1/auth/refresh",
        headers={"X-CSRF-Token": "not-the-cookie"},
    )
    assert wrong_header.status_code == 403
    assert wrong_header.json()["error"]["code"] == "csrf_failed"

    refreshed = client.post(
        "/api/v1/auth/refresh",
        headers={"X-CSRF-Token": first_csrf},
    )
    assert refreshed.status_code == 200, refreshed.text
    assert refreshed.headers["cache-control"] == "no-store"
    second_access, second_refresh, second_csrf = auth_tokens(refreshed)
    assert second_access != first_access
    assert second_refresh != first_refresh
    assert second_csrf != first_csrf
    assert refreshed.json()["csrf_token"] == second_csrf

    sessions = fetch_all(
        database_url,
        "SELECT id, refresh_token_hash, revoked_reason, revoked_at FROM auth_sessions",
    )
    assert len(sessions) == 2
    by_hash = {row["refresh_token_hash"]: row for row in sessions}
    first_hash = hashlib.sha256(first_refresh.encode("utf-8")).hexdigest()
    second_hash = hashlib.sha256(second_refresh.encode("utf-8")).hexdigest()
    assert by_hash[first_hash]["revoked_reason"] == "rotated"
    assert by_hash[first_hash]["revoked_at"] is not None
    assert by_hash[second_hash]["revoked_reason"] is None
    assert by_hash[second_hash]["revoked_at"] is None

    replay_csrf = "replay-csrf-value"
    client.cookies.clear()
    replayed = client.post(
        "/api/v1/auth/refresh",
        headers={
            "Cookie": f"mh_refresh={first_refresh}; mh_csrf={replay_csrf}",
            "X-CSRF-Token": replay_csrf,
        },
    )
    assert replayed.status_code == 401
    assert replayed.json()["error"]["code"] == "invalid_refresh_token"
    clear_cookies = set_cookie_headers(replayed)
    assert any(
        header.startswith('mh_access=""') and "Max-Age=0" in header for header in clear_cookies
    )
    assert any(header.startswith('mh_refresh=""') for header in clear_cookies)

    sessions = fetch_all(
        database_url,
        "SELECT id, refresh_token_hash, revoked_reason, revoked_at FROM auth_sessions",
    )
    assert all(row["revoked_at"] is not None for row in sessions)
    by_hash = {row["refresh_token_hash"]: row for row in sessions}
    assert by_hash[first_hash]["revoked_reason"] == "rotated"
    assert by_hash[second_hash]["revoked_reason"] == "reuse_detected"

    reuse_audits = fetch_all(
        database_url,
        "SELECT actor_user_id, entity_type, entity_id, metadata FROM audit_logs "
        "WHERE action = 'auth.refresh_reuse_detected'",
    )
    assert len(reuse_audits) == 1
    assert reuse_audits[0]["actor_user_id"] == user_id
    assert reuse_audits[0]["entity_type"] == "auth_session"
    assert reuse_audits[0]["entity_id"] == by_hash[first_hash]["id"]
    assert _metadata(reuse_audits[0]["metadata"]) == {"revoked_sessions": 1}

    with_bearer = client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {second_access}"},
    )
    assert with_bearer.status_code == 401
    assert with_bearer.json()["error"]["code"] == "unauthorized"

    missing_refresh = client.post(
        "/api/v1/auth/refresh",
        headers={
            "Cookie": f"mh_csrf={replay_csrf}",
            "X-CSRF-Token": replay_csrf,
        },
    )
    assert missing_refresh.status_code == 401
    assert missing_refresh.json()["error"]["code"] == "invalid_refresh_token"
    assert any(header.startswith('mh_access=""') for header in set_cookie_headers(missing_refresh))


def test_expired_refresh_token_is_rejected_without_reuse_audit(
    api_client: TestClient,
    auth_settings: Settings,
) -> None:
    database_url = auth_settings.database_url
    registered = register_user(api_client)
    assert registered.status_code == 201
    _, refresh_token, _ = auth_tokens(registered)
    refresh_hash = hashlib.sha256(refresh_token.encode("utf-8")).hexdigest()
    execute_sql(
        database_url,
        "UPDATE auth_sessions SET expires_at = now() - interval '1 minute' "
        "WHERE refresh_token_hash = :hash",
        {"hash": refresh_hash},
    )

    csrf_token = "expired-csrf"
    api_client.cookies.clear()
    response = api_client.post(
        "/api/v1/auth/refresh",
        headers={
            "Cookie": f"mh_refresh={refresh_token}; mh_csrf={csrf_token}",
            "X-CSRF-Token": csrf_token,
        },
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_refresh_token"
    session_row = fetch_all(
        database_url,
        "SELECT revoked_at, revoked_reason FROM auth_sessions WHERE refresh_token_hash = :hash",
        {"hash": refresh_hash},
    )[0]
    assert session_row["revoked_at"] is None
    assert session_row["revoked_reason"] is None
    reuse_audits = fetch_all(
        database_url,
        "SELECT id FROM audit_logs WHERE action = 'auth.refresh_reuse_detected'",
    )
    assert reuse_audits == []


def test_logout_revokes_session_clears_cookies_and_is_idempotent(
    api_client: TestClient,
    auth_settings: Settings,
) -> None:
    client = api_client
    database_url = auth_settings.database_url
    registered = register_user(client)
    assert registered.status_code == 201
    access_token, refresh_token, csrf_token = auth_tokens(registered)

    without_csrf = client.post("/api/v1/auth/logout")
    assert without_csrf.status_code == 403
    assert without_csrf.json()["error"]["code"] == "csrf_failed"
    assert client.get("/api/v1/users/me").status_code == 200

    logout_response = client.post(
        "/api/v1/auth/logout",
        headers={"X-CSRF-Token": csrf_token},
    )
    assert logout_response.status_code == 204
    assert logout_response.content == b""
    cleared = set_cookie_headers(logout_response)
    assert len(cleared) == 3
    assert all("Max-Age=0" in header for header in cleared)

    sessions = fetch_all(
        database_url,
        "SELECT revoked_reason, revoked_at FROM auth_sessions",
    )
    assert sessions[0]["revoked_reason"] == "logout"
    assert sessions[0]["revoked_at"] is not None
    audits = fetch_all(
        database_url,
        "SELECT actor_user_id, entity_type, entity_id FROM audit_logs WHERE action = 'auth.logout'",
    )
    assert len(audits) == 1
    assert audits[0]["entity_type"] == "auth_session"

    me_with_access = client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert me_with_access.status_code == 401
    assert me_with_access.json()["error"]["code"] == "unauthorized"

    replay_csrf = "logout-replay-csrf"
    client.cookies.clear()
    repeated = client.post(
        "/api/v1/auth/logout",
        headers={
            "Cookie": f"mh_refresh={refresh_token}; mh_csrf={replay_csrf}",
            "X-CSRF-Token": replay_csrf,
        },
    )
    assert repeated.status_code == 204
    assert (
        len(fetch_all(database_url, "SELECT id FROM audit_logs WHERE action = 'auth.logout'")) == 1
    )


def test_logout_can_revoke_session_from_access_cookie_alone(
    api_client: TestClient,
    auth_settings: Settings,
) -> None:
    registered = register_user(api_client)
    assert registered.status_code == 201
    access_token, _, _ = auth_tokens(registered)
    csrf_token = "access-only-csrf"
    api_client.cookies.clear()

    response = api_client.post(
        "/api/v1/auth/logout",
        headers={
            "Cookie": f"mh_access={access_token}; mh_csrf={csrf_token}",
            "X-CSRF-Token": csrf_token,
        },
    )

    assert response.status_code == 204
    sessions = fetch_all(
        auth_settings.database_url,
        "SELECT revoked_reason FROM auth_sessions",
    )
    assert sessions == [{"revoked_reason": "logout"}]


def test_access_tokens_reject_tampering_malformed_expired_and_revoked_sessions(
    api_client: TestClient,
    auth_settings: Settings,
) -> None:
    client = api_client
    database_url = auth_settings.database_url
    registered = register_user(client)
    assert registered.status_code == 201
    access_token, _, _ = auth_tokens(registered)
    client.cookies.clear()

    ok = client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert ok.status_code == 200

    tampered = ("A" if access_token[0] != "A" else "B") + access_token[1:]
    for headers in (
        {"Authorization": f"Bearer {tampered}"},
        {"Authorization": f"Bearer {access_token}x"},
        {"Authorization": "Bearer "},
        {"Authorization": "Basic abc"},
    ):
        response = client.get("/api/v1/users/me", headers=headers)
        assert response.status_code == 401
        error = response.json()["error"]
        assert error["code"] == "unauthorized"
        assert response.headers["www-authenticate"] == "Bearer"

    unauthenticated = client.get("/api/v1/users/me")
    assert unauthenticated.status_code == 401
    assert unauthenticated.json()["error"]["code"] == "unauthorized"

    secret = auth_settings.jwt_secret.get_secret_value()
    claims = decode_access_token(access_token, secret=secret)
    expired_token, _ = create_access_token(
        user_id=claims.user_id,
        session_id=claims.session_id,
        secret=secret,
        ttl_seconds=60,
        now=utcnow() - timedelta(hours=2),
    )
    expired_response = client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert expired_response.status_code == 401

    wrong_key_token, _ = create_access_token(
        user_id=claims.user_id,
        session_id=claims.session_id,
        secret="another-jwt-secret-0123456789abcdefghij",
        ttl_seconds=60,
        now=utcnow(),
    )
    wrong_key_response = client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {wrong_key_token}"},
    )
    assert wrong_key_response.status_code == 401

    execute_sql(
        database_url,
        "UPDATE auth_sessions SET expires_at = now() - interval '1 minute'",
    )
    expired_session_response = client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert expired_session_response.status_code == 401
    assert expired_session_response.json()["error"]["code"] == "unauthorized"
