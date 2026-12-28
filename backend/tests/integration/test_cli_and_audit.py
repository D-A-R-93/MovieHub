from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app import cli
from app.core.config import Settings
from app.main import create_app
from tests.integration.helpers import (
    DEFAULT_PASSWORD,
    auth_tokens,
    csrf_headers,
    execute_sql,
    fetch_all,
    login_user,
    register_user,
)

pytestmark = pytest.mark.integration


def _metadata(value: Any) -> dict[str, Any]:
    if isinstance(value, str):
        parsed: dict[str, Any] = json.loads(value)
        return parsed
    assert isinstance(value, dict)
    return value


def test_admin_bootstrap_cli_promotes_only_existing_active_users(
    auth_settings: Settings,
    capsys: pytest.CaptureFixture[str],
) -> None:
    database_url = auth_settings.database_url
    with TestClient(create_app(auth_settings)) as client:
        registered = register_user(client, username="dave", email="dave@example.com")
        assert registered.status_code == 201
        dave_id = registered.json()["user"]["id"]
        second = register_user(client, username="erin", email="erin@example.com")
        assert second.status_code == 201
    execute_sql(
        database_url,
        "UPDATE users SET status = 'suspended' WHERE username = 'erin'",
    )

    promoted = asyncio.run(cli.run(["promote-admin", "dave"], settings=auth_settings))
    output = capsys.readouterr()
    assert promoted == 0
    assert "Promoted user 'dave' to admin." in output.out
    user_rows = fetch_all(
        database_url,
        "SELECT role FROM users WHERE id = :id",
        {"id": dave_id},
    )
    assert user_rows == [{"role": "admin"}]
    audits = fetch_all(
        database_url,
        "SELECT actor_user_id, action, entity_type, entity_id, request_id, ip_hash, metadata "
        "FROM audit_logs WHERE action = 'admin.bootstrap_promoted'",
    )
    assert len(audits) == 1
    assert audits[0]["actor_user_id"] is None
    assert audits[0]["entity_type"] == "user"
    assert audits[0]["entity_id"] == dave_id
    assert audits[0]["request_id"] is None
    assert audits[0]["ip_hash"] is None
    assert _metadata(audits[0]["metadata"]) == {"role": "admin"}

    promoted_again = asyncio.run(
        cli.run(["promote-admin", "DAVE@EXAMPLE.COM"], settings=auth_settings)
    )
    again_output = capsys.readouterr()
    assert promoted_again == 0
    assert "already an admin" in again_output.out
    assert (
        len(
            fetch_all(
                database_url,
                "SELECT id FROM audit_logs WHERE action = 'admin.bootstrap_promoted'",
            )
        )
        == 1
    )

    missing = asyncio.run(cli.run(["promote-admin", "nobody"], settings=auth_settings))
    missing_output = capsys.readouterr()
    assert missing == 1
    assert "No user found" in missing_output.err

    inactive = asyncio.run(cli.run(["promote-admin", "erin"], settings=auth_settings))
    inactive_output = capsys.readouterr()
    assert inactive == 1
    assert "not active" in inactive_output.err
    erin_roles = fetch_all(
        database_url,
        "SELECT role FROM users WHERE username = 'erin'",
    )
    assert erin_roles == [{"role": "user"}]


def test_audit_logs_record_hashed_ip_and_never_store_secrets_or_identifiers(
    api_client: TestClient,
    auth_settings: Settings,
) -> None:
    database_url = auth_settings.database_url
    ip_address = "198.51.100.77"
    headers = {"X-Real-IP": ip_address}
    username = "audituser"
    email = "audit@example.com"
    password = DEFAULT_PASSWORD

    registered = register_user(
        api_client,
        username=username,
        email=email,
        password=password,
        headers=headers,
    )
    assert registered.status_code == 201
    access_token, refresh_token, csrf_token = auth_tokens(registered)
    register_request_id = registered.headers["x-request-id"]

    logout_response = api_client.post(
        "/api/v1/auth/logout",
        headers=csrf_headers(csrf_token, headers),
    )
    assert logout_response.status_code == 204
    logout_request_id = logout_response.headers["x-request-id"]

    api_client.cookies.clear()
    wrong_login = login_user(
        api_client,
        identifier=email,
        password="WrongSecret9!",
        headers=headers,
    )
    assert wrong_login.status_code == 401
    login_failed_request_id = wrong_login.headers["x-request-id"]

    audit_rows = fetch_all(
        database_url,
        "SELECT actor_user_id, action, entity_type, entity_id, request_id, ip_hash, metadata "
        "FROM audit_logs ORDER BY created_at",
    )
    assert [row["action"] for row in audit_rows] == [
        "auth.register",
        "auth.logout",
        "auth.login_failed",
    ]
    assert audit_rows[0]["request_id"] == register_request_id
    assert audit_rows[1]["request_id"] == logout_request_id
    assert audit_rows[2]["request_id"] == login_failed_request_id
    assert all(row["request_id"] for row in audit_rows)
    for row in audit_rows:
        assert isinstance(row["ip_hash"], str)
        assert len(row["ip_hash"]) == 64
        assert int(row["ip_hash"], 16) >= 0
        assert ip_address not in row["ip_hash"]
    assert len({row["ip_hash"] for row in audit_rows}) == 1
    assert _metadata(audit_rows[2]["metadata"]) == {"reason": "invalid_credentials"}

    sessions = fetch_all(
        database_url,
        "SELECT ip_hash, user_agent, refresh_token_hash FROM auth_sessions",
    )
    assert len(sessions) == 1
    assert sessions[0]["ip_hash"] == audit_rows[0]["ip_hash"]
    assert ip_address not in sessions[0]["ip_hash"]

    dump = json.dumps(audit_rows, default=str)
    for secret in (
        ip_address,
        username,
        email,
        password,
        access_token,
        refresh_token,
        sessions[0]["refresh_token_hash"],
    ):
        assert secret not in dump


def test_sync_catalog_cli_without_tmdb_key_reports_not_configured(
    auth_settings: Settings,
    capsys: pytest.CaptureFixture[str],
) -> None:
    unconfigured = auth_settings.model_copy(update={"tmdb_api_key": None})
    assert unconfigured.tmdb_configured is False

    exit_code = asyncio.run(cli.run(["sync-catalog", "incremental"], settings=unconfigured))
    output = capsys.readouterr()

    assert exit_code == 1
    assert "not configured" in output.err
    assert "TMDB_API_KEY" in output.err
    assert output.out == ""
    runs = fetch_all(
        auth_settings.database_url,
        "SELECT id FROM catalog_sync_runs",
    )
    assert runs == []
    titles = fetch_all(auth_settings.database_url, "SELECT id FROM titles")
    assert titles == []
