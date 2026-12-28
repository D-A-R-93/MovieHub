"""Create streaming availability and subtitle tables.

Revision ID: 0004_streaming
Revises: 0003_search_indexes
Create Date: 2026-12-28
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_streaming"
down_revision: str | None = "0003_search_indexes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _id_column() -> sa.Column[sa.Uuid]:
    return sa.Column(
        "id",
        sa.Uuid(as_uuid=True),
        server_default=sa.text("gen_random_uuid()"),
        nullable=False,
    )


def _created_at_column() -> sa.Column[sa.DateTime]:
    return sa.Column(
        "created_at",
        sa.DateTime(timezone=True),
        server_default=sa.func.now(),
        nullable=False,
    )


def _updated_at_column() -> sa.Column[sa.DateTime]:
    return sa.Column(
        "updated_at",
        sa.DateTime(timezone=True),
        server_default=sa.func.now(),
        nullable=False,
    )


def upgrade() -> None:
    op.create_table(
        "streaming_providers",
        _id_column(),
        sa.Column("slug", sa.String(length=60), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("logo_url", sa.Text(), nullable=True),
        sa.Column("homepage_url", sa.Text(), nullable=True),
        sa.Column(
            "integration_type",
            sa.String(length=16),
            server_default=sa.text("'deep_link'"),
            nullable=False,
        ),
        sa.Column(
            "watch_party_allowed",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        _created_at_column(),
        _updated_at_column(),
        sa.PrimaryKeyConstraint("id", name="pk_streaming_providers"),
        sa.UniqueConstraint("slug", name="uq_streaming_providers__slug"),
        sa.CheckConstraint(
            "integration_type IN ('deep_link', 'partner_api', 'manual')",
            name="ck_streaming_providers__integration_type",
        ),
    )

    op.create_table(
        "streaming_sources",
        _id_column(),
        sa.Column("provider_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("title_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("season_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("episode_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("region", sa.String(length=2), nullable=False),
        sa.Column("offer_type", sa.String(length=16), nullable=False),
        sa.Column(
            "quality",
            sa.String(length=8),
            server_default=sa.text("'unknown'"),
            nullable=False,
        ),
        sa.Column("deep_link_url", sa.Text(), nullable=False),
        sa.Column("available_from", sa.Date(), nullable=True),
        sa.Column("available_to", sa.Date(), nullable=True),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        _created_at_column(),
        _updated_at_column(),
        sa.ForeignKeyConstraint(
            ["provider_id"],
            ["streaming_providers.id"],
            name="fk_streaming_sources__provider_id__streaming_providers",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["title_id"],
            ["titles.id"],
            name="fk_streaming_sources__title_id__titles",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["season_id"],
            ["seasons.id"],
            name="fk_streaming_sources__season_id__seasons",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["episode_id"],
            ["episodes.id"],
            name="fk_streaming_sources__episode_id__episodes",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_streaming_sources"),
        sa.UniqueConstraint(
            "provider_id",
            "title_id",
            "season_id",
            "episode_id",
            "region",
            "offer_type",
            "quality",
            name="uq_streaming_sources__natural_key",
            postgresql_nulls_not_distinct=True,
        ),
        sa.CheckConstraint(
            "offer_type IN ('flatrate', 'rent', 'buy', 'free', 'ads')",
            name="ck_streaming_sources__offer_type",
        ),
        sa.CheckConstraint(
            "quality IN ('sd', 'hd', 'uhd', 'unknown')",
            name="ck_streaming_sources__quality",
        ),
        sa.CheckConstraint(
            "region ~ '^[A-Z]{2}$'",
            name="ck_streaming_sources__region_format",
        ),
        sa.CheckConstraint(
            "episode_id IS NULL OR season_id IS NULL",
            name="ck_streaming_sources__episode_requires_no_season",
        ),
        sa.CheckConstraint(
            "available_to IS NULL OR available_from IS NULL OR available_to >= available_from",
            name="ck_streaming_sources__availability_window",
        ),
    )
    op.create_index(
        "ix_streaming_sources__title_region_offer",
        "streaming_sources",
        ["title_id", "region", "offer_type"],
        postgresql_where=sa.text("is_active"),
    )
    op.create_index(
        "ix_streaming_sources__provider_id",
        "streaming_sources",
        ["provider_id"],
    )
    op.create_index(
        "ix_streaming_sources__season_id",
        "streaming_sources",
        ["season_id"],
        postgresql_where=sa.text("season_id IS NOT NULL"),
    )
    op.create_index(
        "ix_streaming_sources__episode_id",
        "streaming_sources",
        ["episode_id"],
        postgresql_where=sa.text("episode_id IS NOT NULL"),
    )

    op.create_table(
        "subtitles",
        _id_column(),
        sa.Column("title_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("episode_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("language", sa.String(length=10), nullable=False),
        sa.Column("label", sa.String(length=120), nullable=False),
        sa.Column("format", sa.String(length=8), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column(
            "is_forced",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column(
            "is_sdh",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("uploaded_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        _created_at_column(),
        _updated_at_column(),
        sa.ForeignKeyConstraint(
            ["title_id"],
            ["titles.id"],
            name="fk_subtitles__title_id__titles",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["episode_id"],
            ["episodes.id"],
            name="fk_subtitles__episode_id__episodes",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by_user_id"],
            ["users.id"],
            name="fk_subtitles__uploaded_by_user_id__users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_subtitles"),
        sa.UniqueConstraint(
            "title_id",
            "episode_id",
            "language",
            "label",
            "source_url",
            name="uq_subtitles__title_episode_language_label_source_url",
            postgresql_nulls_not_distinct=True,
        ),
        sa.CheckConstraint("format IN ('vtt', 'srt')", name="ck_subtitles__format"),
        sa.CheckConstraint(
            "source IN ('provider', 'licensed', 'user')",
            name="ck_subtitles__source",
        ),
    )
    op.create_index(
        "ix_subtitles__title_episode_language",
        "subtitles",
        ["title_id", "episode_id", "language"],
    )


def downgrade() -> None:
    op.drop_index("ix_subtitles__title_episode_language", table_name="subtitles")
    op.drop_table("subtitles")
    op.drop_index("ix_streaming_sources__episode_id", table_name="streaming_sources")
    op.drop_index("ix_streaming_sources__season_id", table_name="streaming_sources")
    op.drop_index("ix_streaming_sources__provider_id", table_name="streaming_sources")
    op.drop_index("ix_streaming_sources__title_region_offer", table_name="streaming_sources")
    op.drop_table("streaming_sources")
    op.drop_table("streaming_providers")
