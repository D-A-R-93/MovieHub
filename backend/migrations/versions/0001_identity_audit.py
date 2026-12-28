"""Create identity, session, preference, and audit tables.

Revision ID: 0001_identity_audit
Revises:
Create Date: 2026-12-28
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_identity_audit"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column(
            "id", sa.Uuid(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("username", sa.String(length=32), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("password_hash", sa.Text(), nullable=True),
        sa.Column("role", sa.String(length=16), server_default=sa.text("'user'"), nullable=False),
        sa.Column(
            "status", sa.String(length=16), server_default=sa.text("'active'"), nullable=False
        ),
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.CheckConstraint("username ~ '^[a-z0-9_]{3,32}$'", name="ck_users__username_format"),
        sa.CheckConstraint("role IN ('user', 'moderator', 'admin')", name="ck_users__role"),
        sa.CheckConstraint("status IN ('active', 'suspended', 'deleted')", name="ck_users__status"),
    )
    op.create_index("uq_users__username_lower", "users", [sa.text("lower(username)")], unique=True)
    op.create_index(
        "uq_users__email_lower",
        "users",
        [sa.text("lower(email)")],
        unique=True,
        postgresql_where=sa.text("email IS NOT NULL"),
    )

    op.create_table(
        "user_profiles",
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("display_name", sa.String(length=80), nullable=False),
        sa.Column("bio", sa.String(length=500), nullable=True),
        sa.Column("avatar_url", sa.Text(), nullable=True),
        sa.Column("banner_url", sa.Text(), nullable=True),
        sa.Column("locale", sa.String(length=10), server_default=sa.text("'fa'"), nullable=False),
        sa.Column(
            "profile_visibility",
            sa.String(length=16),
            server_default=sa.text("'public'"),
            nullable=False,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_user_profiles__user_id__users", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("user_id", name="pk_user_profiles"),
        sa.CheckConstraint("locale IN ('fa', 'en')", name="ck_user_profiles__locale"),
        sa.CheckConstraint(
            "profile_visibility IN ('public', 'followers', 'private')",
            name="ck_user_profiles__profile_visibility",
        ),
    )

    op.create_table(
        "user_preferences",
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "preferred_locale", sa.String(length=10), server_default=sa.text("'fa'"), nullable=False
        ),
        sa.Column("preferred_region", sa.CHAR(length=2), nullable=True),
        sa.Column(
            "spoiler_level",
            sa.String(length=16),
            server_default=sa.text("'moderate'"),
            nullable=False,
        ),
        sa.Column(
            "autoplay_trailers", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("reduced_motion", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "recommendation_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_user_preferences__user_id__users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", name="pk_user_preferences"),
        sa.CheckConstraint(
            "preferred_locale IN ('fa', 'en')", name="ck_user_preferences__preferred_locale"
        ),
        sa.CheckConstraint(
            "preferred_region IS NULL OR preferred_region ~ '^[A-Z]{2}$'",
            name="ck_user_preferences__preferred_region_format",
        ),
        sa.CheckConstraint(
            "spoiler_level IN ('none', 'moderate', 'strict')",
            name="ck_user_preferences__spoiler_level",
        ),
    )

    op.create_table(
        "user_identities",
        sa.Column(
            "id", sa.Uuid(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("provider_subject", sa.String(length=191), nullable=False),
        sa.Column("provider_username", sa.String(length=128), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "last_used_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_user_identities__user_id__users", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_user_identities"),
        sa.UniqueConstraint(
            "provider", "provider_subject", name="uq_user_identities__provider_provider_subject"
        ),
        sa.UniqueConstraint("user_id", "provider", name="uq_user_identities__user_id_provider"),
        sa.CheckConstraint(
            "provider IN ('telegram', 'google', 'email')", name="ck_user_identities__provider"
        ),
    )

    op.create_table(
        "auth_sessions",
        sa.Column(
            "id", sa.Uuid(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("refresh_token_hash", sa.CHAR(length=64), nullable=False),
        sa.Column("user_agent", sa.String(length=512), nullable=True),
        sa.Column("ip_hash", sa.CHAR(length=64), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "last_used_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_reason", sa.String(length=32), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_auth_sessions__user_id__users", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_auth_sessions"),
        sa.UniqueConstraint("refresh_token_hash", name="uq_auth_sessions__refresh_token_hash"),
        sa.CheckConstraint(
            "refresh_token_hash ~ '^[0-9a-f]{64}$'",
            name="ck_auth_sessions__refresh_token_hash_format",
        ),
        sa.CheckConstraint(
            "ip_hash IS NULL OR ip_hash ~ '^[0-9a-f]{64}$'",
            name="ck_auth_sessions__ip_hash_format",
        ),
        sa.CheckConstraint(
            "revoked_reason IS NULL OR revoked_reason IN "
            "('logout', 'rotated', 'reuse_detected', 'account_deleted', 'admin')",
            name="ck_auth_sessions__revoked_reason",
        ),
    )
    op.create_index(
        "ix_auth_sessions__user_active",
        "auth_sessions",
        ["user_id", "expires_at"],
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    op.create_index("ix_auth_sessions__expires_at", "auth_sessions", ["expires_at"])

    op.create_table(
        "audit_logs",
        sa.Column(
            "id", sa.Uuid(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("actor_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("entity_type", sa.String(length=60), nullable=True),
        sa.Column("entity_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("request_id", sa.String(length=64), nullable=True),
        sa.Column("ip_hash", sa.CHAR(length=64), nullable=True),
        sa.Column(
            "metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            name="fk_audit_logs__actor_user_id__users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_audit_logs"),
        sa.CheckConstraint(
            "ip_hash IS NULL OR ip_hash ~ '^[0-9a-f]{64}$'",
            name="ck_audit_logs__ip_hash_format",
        ),
    )
    op.create_index(
        "ix_audit_logs__actor_user_id_created_at",
        "audit_logs",
        ["actor_user_id", "created_at"],
    )
    op.create_index(
        "ix_audit_logs__entity_type_entity_id_created_at",
        "audit_logs",
        ["entity_type", "entity_id", "created_at"],
    )
    op.create_index("ix_audit_logs__created_at", "audit_logs", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_audit_logs__created_at", table_name="audit_logs")
    op.drop_index("ix_audit_logs__entity_type_entity_id_created_at", table_name="audit_logs")
    op.drop_index("ix_audit_logs__actor_user_id_created_at", table_name="audit_logs")
    op.drop_table("audit_logs")

    op.drop_index("ix_auth_sessions__expires_at", table_name="auth_sessions")
    op.drop_index("ix_auth_sessions__user_active", table_name="auth_sessions")
    op.drop_table("auth_sessions")

    op.drop_table("user_identities")

    op.drop_table("user_preferences")
    op.drop_table("user_profiles")

    op.drop_index("uq_users__email_lower", table_name="users")
    op.drop_index("uq_users__username_lower", table_name="users")
    op.drop_table("users")
