from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from tests.integration.helpers import (
    DEFAULT_PASSWORD,
    auth_tokens,
    csrf_headers,
    fetch_all,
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


def test_profile_updates_validate_and_require_csrf_for_cookie_auth(
    api_client: TestClient,
) -> None:
    client = api_client
    registered = register_user(client, username="alice", display_name="Alice")
    assert registered.status_code == 201
    _, _, csrf_token = auth_tokens(registered)

    missing_csrf = client.patch(
        "/api/v1/users/me/profile",
        json={"display_name": "No CSRF"},
    )
    assert missing_csrf.status_code == 403
    assert missing_csrf.json()["error"]["code"] == "csrf_failed"

    updated = client.patch(
        "/api/v1/users/me/profile",
        json={
            "display_name": "  Alice Updated  ",
            "bio": "Hello there",
            "avatar_url": "https://cdn.example.com/avatar.png",
            "banner_url": "http://example.com/banner.jpg",
            "locale": "en",
            "profile_visibility": "private",
        },
        headers=csrf_headers(csrf_token),
    )
    assert updated.status_code == 200, updated.text
    assert updated.headers["cache-control"] == "no-store"
    profile = updated.json()["profile"]
    assert profile["display_name"] == "Alice Updated"
    assert profile["bio"] == "Hello there"
    assert profile["avatar_url"] == "https://cdn.example.com/avatar.png"
    assert profile["banner_url"] == "http://example.com/banner.jpg"
    assert profile["locale"] == "en"
    assert profile["profile_visibility"] == "private"

    cleared = client.patch(
        "/api/v1/users/me/profile",
        json={
            "bio": None,
            "avatar_url": None,
            "banner_url": None,
            "profile_visibility": "public",
        },
        headers=csrf_headers(csrf_token),
    )
    assert cleared.status_code == 200
    cleared_profile = cleared.json()["profile"]
    assert cleared_profile["bio"] is None
    assert cleared_profile["avatar_url"] is None
    assert cleared_profile["banner_url"] is None
    assert cleared_profile["profile_visibility"] == "public"
    assert cleared_profile["display_name"] == "Alice Updated"

    invalid_payloads: list[dict[str, Any]] = [
        {"display_name": None},
        {"display_name": "   "},
        {"avatar_url": "javascript:alert(1)"},
        {"banner_url": "ftp://example.com/banner.jpg"},
        {"avatar_url": "https://example.com/" + "a" * 2048},
        {"locale": "de"},
        {"profile_visibility": "friends"},
        {"display_name": "x" * 81},
        {"bio": "x" * 501},
        {"role": "admin"},
    ]
    for payload in invalid_payloads:
        response = client.patch(
            "/api/v1/users/me/profile",
            json=payload,
            headers=csrf_headers(csrf_token),
        )
        assert response.status_code == 422, payload
        assert response.json()["error"]["code"] == "validation_error"

    me = client.get("/api/v1/users/me")
    assert me.status_code == 200
    assert me.json()["profile"]["display_name"] == "Alice Updated"
    assert me.json()["profile"]["bio"] is None


def test_preferences_updates_normalize_region_and_require_csrf(
    api_client: TestClient,
) -> None:
    client = api_client
    registered = register_user(client, username="alice")
    assert registered.status_code == 201
    _, _, csrf_token = auth_tokens(registered)

    missing_csrf = client.patch(
        "/api/v1/users/me/preferences",
        json={"preferred_locale": "en"},
    )
    assert missing_csrf.status_code == 403
    assert missing_csrf.json()["error"]["code"] == "csrf_failed"

    updated = client.patch(
        "/api/v1/users/me/preferences",
        json={
            "preferred_locale": "en",
            "preferred_region": "ir",
            "spoiler_level": "none",
            "autoplay_trailers": True,
            "reduced_motion": True,
            "recommendation_enabled": False,
        },
        headers=csrf_headers(csrf_token),
    )
    assert updated.status_code == 200, updated.text
    preferences = updated.json()["preferences"]
    assert preferences["preferred_locale"] == "en"
    assert preferences["preferred_region"] == "IR"
    assert preferences["spoiler_level"] == "none"
    assert preferences["autoplay_trailers"] is True
    assert preferences["reduced_motion"] is True
    assert preferences["recommendation_enabled"] is False

    cleared = client.patch(
        "/api/v1/users/me/preferences",
        json={"preferred_region": None},
        headers=csrf_headers(csrf_token),
    )
    assert cleared.status_code == 200
    assert cleared.json()["preferences"]["preferred_region"] is None

    invalid_payloads: list[dict[str, Any]] = [
        {"preferred_region": "USA"},
        {"preferred_region": "12"},
        {"preferred_locale": None},
        {"spoiler_level": None},
        {"spoiler_level": "always"},
        {"preferred_locale": "de"},
        {"autoplay_trailers": None},
        {"reduced_motion": None},
        {"recommendation_enabled": None},
        {"unknown_field": True},
    ]
    for payload in invalid_payloads:
        response = client.patch(
            "/api/v1/users/me/preferences",
            json=payload,
            headers=csrf_headers(csrf_token),
        )
        assert response.status_code == 422, payload
        assert response.json()["error"]["code"] == "validation_error"

    me = client.get("/api/v1/users/me")
    assert me.status_code == 200
    assert me.json()["preferences"]["preferred_region"] is None
    assert me.json()["preferences"]["recommendation_enabled"] is False


def test_bearer_auth_allows_csrf_exempt_mutations_and_takes_precedence(
    api_client: TestClient,
) -> None:
    client = api_client
    registered = register_user(client, username="alice")
    assert registered.status_code == 201
    access_token, _, _ = auth_tokens(registered)
    client.cookies.clear()
    bearer_headers = {"Authorization": f"Bearer {access_token}"}

    profile_update = client.patch(
        "/api/v1/users/me/profile",
        json={"display_name": "Bearer Updated"},
        headers=bearer_headers,
    )
    assert profile_update.status_code == 200, profile_update.text
    assert profile_update.json()["profile"]["display_name"] == "Bearer Updated"

    preferences_update = client.patch(
        "/api/v1/users/me/preferences",
        json={"preferred_region": "us", "autoplay_trailers": True},
        headers=bearer_headers,
    )
    assert preferences_update.status_code == 200
    assert preferences_update.json()["preferences"]["preferred_region"] == "US"
    assert preferences_update.json()["preferences"]["autoplay_trailers"] is True

    me = client.get("/api/v1/users/me", headers=bearer_headers)
    assert me.status_code == 200
    assert me.json()["profile"]["display_name"] == "Bearer Updated"

    malformed_bearer = client.get(
        "/api/v1/users/me",
        headers={
            "Authorization": "Bearer not-a-token",
            "Cookie": f"mh_access={access_token}",
        },
    )
    assert malformed_bearer.status_code == 401
    assert malformed_bearer.json()["error"]["code"] == "unauthorized"

    cookie_without_csrf = client.patch(
        "/api/v1/users/me/profile",
        json={"display_name": "Should Fail"},
        headers={"Cookie": f"mh_access={access_token}"},
    )
    assert cookie_without_csrf.status_code == 403
    assert cookie_without_csrf.json()["error"]["code"] == "csrf_failed"

    csrf_value = "explicit-cookie-csrf"
    cookie_with_csrf = client.patch(
        "/api/v1/users/me/profile",
        json={"display_name": "Cookie CSRF OK"},
        headers={
            "Cookie": f"mh_access={access_token}; mh_csrf={csrf_value}",
            "X-CSRF-Token": csrf_value,
        },
    )
    assert cookie_with_csrf.status_code == 200
    assert cookie_with_csrf.json()["profile"]["display_name"] == "Cookie CSRF OK"

    wrong_csrf = client.patch(
        "/api/v1/users/me/profile",
        json={"display_name": "Should Fail"},
        headers={
            "Cookie": f"mh_access={access_token}; mh_csrf={csrf_value}",
            "X-CSRF-Token": "different-value",
        },
    )
    assert wrong_csrf.status_code == 403
    assert wrong_csrf.json()["error"]["code"] == "csrf_failed"


def test_delete_account_wrong_password_then_anonymize_and_reregister(
    api_client: TestClient,
    auth_settings: Settings,
) -> None:
    client = api_client
    database_url = auth_settings.database_url
    registered = register_user(
        client,
        username="Carol",
        email="Carol@Example.com",
        display_name="Carol",
        locale="en",
    )
    assert registered.status_code == 201
    original_user_id = registered.json()["user"]["id"]
    first_access, _, _ = auth_tokens(registered)

    client.cookies.clear()
    second_login = login_user(client, identifier="carol", password=DEFAULT_PASSWORD)
    assert second_login.status_code == 200
    second_access, second_refresh, second_csrf = auth_tokens(second_login)

    profile_update = client.patch(
        "/api/v1/users/me/profile",
        json={
            "bio": "Private bio",
            "avatar_url": "https://cdn.example.com/avatar.png",
            "banner_url": "https://cdn.example.com/banner.png",
        },
        headers=csrf_headers(second_csrf),
    )
    assert profile_update.status_code == 200
    preferences_update = client.patch(
        "/api/v1/users/me/preferences",
        json={"preferred_region": "IR", "recommendation_enabled": True},
        headers=csrf_headers(second_csrf),
    )
    assert preferences_update.status_code == 200

    no_csrf = client.request(
        "DELETE",
        "/api/v1/users/me",
        json={"current_password": DEFAULT_PASSWORD},
    )
    assert no_csrf.status_code == 403
    assert no_csrf.json()["error"]["code"] == "csrf_failed"

    wrong_password = client.request(
        "DELETE",
        "/api/v1/users/me",
        json={"current_password": "WrongHorse9!"},
        headers=csrf_headers(second_csrf),
    )
    assert wrong_password.status_code == 403
    assert wrong_password.json()["error"]["code"] == "invalid_password"
    assert client.get("/api/v1/users/me").status_code == 200

    missing_body = client.request(
        "DELETE",
        "/api/v1/users/me",
        headers=csrf_headers(second_csrf),
    )
    assert missing_body.status_code == 422

    deleted = client.request(
        "DELETE",
        "/api/v1/users/me",
        json={"current_password": DEFAULT_PASSWORD},
        headers=csrf_headers(second_csrf),
    )
    assert deleted.status_code == 204, deleted.text
    assert deleted.content == b""
    cleared = set_cookie_headers(deleted)
    assert len(cleared) == 3
    assert all("Max-Age=0" in header for header in cleared)

    users = fetch_all(
        database_url,
        "SELECT id, username, email, password_hash, status, deleted_at, email_verified_at, role "
        "FROM users WHERE id = :id",
        {"id": original_user_id},
    )
    assert len(users) == 1
    user_row = users[0]
    assert user_row["status"] == "deleted"
    assert user_row["deleted_at"] is not None
    assert user_row["username"].startswith("deleted_")
    assert user_row["username"] != "carol"
    assert len(user_row["username"]) == len("deleted_") + 16
    assert user_row["email"] is None
    assert user_row["password_hash"] is None
    assert user_row["email_verified_at"] is None

    profile = fetch_all(
        database_url,
        "SELECT display_name, bio, avatar_url, banner_url, profile_visibility "
        "FROM user_profiles WHERE user_id = :id",
        {"id": original_user_id},
    )[0]
    assert profile == {
        "display_name": "Deleted user",
        "bio": None,
        "avatar_url": None,
        "banner_url": None,
        "profile_visibility": "private",
    }
    preferences = fetch_all(
        database_url,
        "SELECT preferred_region, recommendation_enabled FROM user_preferences WHERE user_id = :id",
        {"id": original_user_id},
    )[0]
    assert preferences == {"preferred_region": None, "recommendation_enabled": False}

    assert (
        fetch_all(
            database_url,
            "SELECT id FROM user_identities WHERE user_id = :id",
            {"id": original_user_id},
        )
        == []
    )
    sessions = fetch_all(
        database_url,
        "SELECT revoked_at, revoked_reason FROM auth_sessions WHERE user_id = :id",
        {"id": original_user_id},
    )
    assert len(sessions) == 2
    assert all(row["revoked_at"] is not None for row in sessions)
    assert all(row["revoked_reason"] == "account_deleted" for row in sessions)

    delete_audits = fetch_all(
        database_url,
        "SELECT actor_user_id, entity_type, entity_id, metadata FROM audit_logs "
        "WHERE action = 'user.account_deleted'",
    )
    assert len(delete_audits) == 1
    assert delete_audits[0]["actor_user_id"] == original_user_id
    assert delete_audits[0]["entity_type"] == "user"
    assert delete_audits[0]["entity_id"] == original_user_id
    assert _metadata(delete_audits[0]["metadata"]) == {"sessions_revoked": 2}
    all_audits = fetch_all(database_url, "SELECT metadata, request_id, ip_hash FROM audit_logs")
    audit_dump = json.dumps(all_audits, default=str)
    assert DEFAULT_PASSWORD not in audit_dump
    assert "carol@example.com" not in audit_dump
    assert "Private bio" not in audit_dump

    for stale_access in (first_access, second_access):
        response = client.get(
            "/api/v1/users/me",
            headers={"Authorization": f"Bearer {stale_access}"},
        )
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "unauthorized"

    stale_csrf = "stale-csrf"
    stale_refresh = client.post(
        "/api/v1/auth/refresh",
        headers={
            "Cookie": f"mh_refresh={second_refresh}; mh_csrf={stale_csrf}",
            "X-CSRF-Token": stale_csrf,
        },
    )
    assert stale_refresh.status_code == 401
    assert stale_refresh.json()["error"]["code"] == "invalid_refresh_token"

    client.cookies.clear()
    old_login = login_user(client, identifier="carol", password=DEFAULT_PASSWORD)
    assert old_login.status_code == 401
    client.cookies.clear()
    old_login_email = login_user(
        client,
        identifier="carol@example.com",
        password=DEFAULT_PASSWORD,
    )
    assert old_login_email.status_code == 401

    client.cookies.clear()
    re_registered = register_user(
        client,
        username="Carol",
        email="carol@example.com",
        password="NewPassword9!",
    )
    assert re_registered.status_code == 201, re_registered.text
    new_user = re_registered.json()["user"]
    assert new_user["id"] != original_user_id
    assert new_user["username"] == "carol"
    assert new_user["email"] == "carol@example.com"
    assert new_user["status"] == "active"
    assert len(fetch_all(database_url, "SELECT id FROM users")) == 2
