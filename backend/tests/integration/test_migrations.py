from __future__ import annotations

from dataclasses import dataclass

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import Settings
from tests.integration.conftest import run_alembic
from tests.integration.helpers import run_async

pytestmark = pytest.mark.integration

EXPECTED_TABLES = {
    "users",
    "user_profiles",
    "user_preferences",
    "user_identities",
    "auth_sessions",
    "audit_logs",
}
EXPECTED_INDEXES = {
    "uq_users__username_lower",
    "uq_users__email_lower",
    "ix_auth_sessions__user_active",
    "ix_auth_sessions__expires_at",
    "ix_audit_logs__actor_user_id_created_at",
    "ix_audit_logs__entity_type_entity_id_created_at",
    "ix_audit_logs__created_at",
}
EXPECTED_CONSTRAINTS = {
    "pk_users",
    "pk_user_profiles",
    "pk_user_preferences",
    "pk_user_identities",
    "pk_auth_sessions",
    "pk_audit_logs",
    "ck_users__username_format",
    "ck_users__role",
    "ck_users__status",
    "fk_user_profiles__user_id__users",
    "ck_user_profiles__locale",
    "ck_user_profiles__profile_visibility",
    "fk_user_preferences__user_id__users",
    "ck_user_preferences__preferred_locale",
    "ck_user_preferences__preferred_region_format",
    "ck_user_preferences__spoiler_level",
    "fk_user_identities__user_id__users",
    "uq_user_identities__provider_provider_subject",
    "uq_user_identities__user_id_provider",
    "ck_user_identities__provider",
    "fk_auth_sessions__user_id__users",
    "uq_auth_sessions__refresh_token_hash",
    "ck_auth_sessions__refresh_token_hash_format",
    "ck_auth_sessions__ip_hash_format",
    "ck_auth_sessions__revoked_reason",
    "fk_audit_logs__actor_user_id__users",
    "ck_audit_logs__ip_hash_format",
}


@dataclass(frozen=True)
class SchemaSnapshot:
    tables: set[str]
    indexes: dict[str, str]
    constraints: set[str]


async def _snapshot(database_url: str) -> SchemaSnapshot:
    engine = create_async_engine(database_url, poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            tables = set(
                await connection.run_sync(
                    lambda sync_connection: inspect(sync_connection).get_table_names()
                )
            )
            index_rows = (
                await connection.execute(
                    text("SELECT indexname, indexdef FROM pg_indexes WHERE schemaname = 'public'")
                )
            ).all()
            constraint_rows = (
                await connection.execute(
                    text(
                        "SELECT conname FROM pg_constraint "
                        "WHERE connamespace = 'public'::regnamespace"
                    )
                )
            ).all()
            return SchemaSnapshot(
                tables=tables,
                indexes={str(row[0]): str(row[1]) for row in index_rows},
                constraints={str(row[0]) for row in constraint_rows},
            )
    finally:
        await engine.dispose()


def test_migration_downgrade_to_base_and_upgrade_to_head(
    integration_settings: Settings,
) -> None:
    database_url = integration_settings.database_url

    run_alembic(database_url, "downgrade", "base")
    try:
        downgraded = run_async(_snapshot(database_url))
        assert EXPECTED_TABLES.isdisjoint(downgraded.tables)
        assert EXPECTED_INDEXES.isdisjoint(set(downgraded.indexes))
        assert EXPECTED_CONSTRAINTS.isdisjoint(downgraded.constraints)
    finally:
        run_alembic(database_url, "upgrade", "head")

    upgraded = run_async(_snapshot(database_url))
    assert upgraded.tables >= EXPECTED_TABLES
    assert set(upgraded.indexes) >= EXPECTED_INDEXES
    assert upgraded.constraints >= EXPECTED_CONSTRAINTS

    username_index = upgraded.indexes["uq_users__username_lower"]
    email_index = upgraded.indexes["uq_users__email_lower"]
    active_sessions_index = upgraded.indexes["ix_auth_sessions__user_active"]
    assert "UNIQUE INDEX" in username_index
    assert "lower" in username_index.lower()
    assert "UNIQUE INDEX" in email_index
    assert "WHERE (email IS NOT NULL)" in email_index
    assert "WHERE (revoked_at IS NULL)" in active_sessions_index
