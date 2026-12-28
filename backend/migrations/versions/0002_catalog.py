"""Create catalog and catalog sync tables.

Revision ID: 0002_catalog
Revises: 0001_identity_audit
Create Date: 2026-12-28
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_catalog"
down_revision: str | None = "0001_identity_audit"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TITLE_STATUSES = (
    "'announced', 'in_production', 'post_production', 'released', "
    "'returning_series', 'ended', 'canceled'"
)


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
        "titles",
        _id_column(),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("slug", sa.String(length=160), nullable=False),
        sa.Column("original_title", sa.String(length=500), nullable=False),
        sa.Column("original_language", sa.String(length=10), nullable=False),
        sa.Column(
            "status", sa.String(length=24), server_default=sa.text("'announced'"), nullable=False
        ),
        sa.Column("first_release_date", sa.Date(), nullable=True),
        sa.Column("popularity", sa.Numeric(10, 3), server_default=sa.text("0"), nullable=False),
        sa.Column("vote_average", sa.Numeric(3, 1), server_default=sa.text("0"), nullable=False),
        sa.Column("vote_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("poster_url", sa.Text(), nullable=True),
        sa.Column("backdrop_url", sa.Text(), nullable=True),
        sa.Column("merged_into_title_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        _created_at_column(),
        _updated_at_column(),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["merged_into_title_id"],
            ["titles.id"],
            name="fk_titles__merged_into_title_id__titles",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_titles"),
        sa.UniqueConstraint("slug", name="uq_titles__slug"),
        sa.CheckConstraint("kind IN ('movie', 'tv_show')", name="ck_titles__kind"),
        sa.CheckConstraint(f"status IN ({_TITLE_STATUSES})", name="ck_titles__status"),
        sa.CheckConstraint("popularity >= 0", name="ck_titles__popularity_nonnegative"),
        sa.CheckConstraint("vote_average BETWEEN 0 AND 10", name="ck_titles__vote_average_range"),
        sa.CheckConstraint("vote_count >= 0", name="ck_titles__vote_count_nonnegative"),
        sa.CheckConstraint(
            "merged_into_title_id IS NULL OR merged_into_title_id <> id",
            name="ck_titles__merged_into_not_self",
        ),
    )
    op.create_index(
        "ix_titles__kind_popularity",
        "titles",
        ["kind", sa.text("popularity DESC")],
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "ix_titles__first_release_date",
        "titles",
        [sa.text("first_release_date DESC")],
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index("ix_titles__original_language", "titles", ["original_language"])
    op.create_index("ix_titles__merged_into_title_id", "titles", ["merged_into_title_id"])

    op.create_table(
        "movies",
        sa.Column("title_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("runtime_minutes", sa.Integer(), nullable=True),
        sa.Column("budget", sa.BigInteger(), nullable=True),
        sa.Column("revenue", sa.BigInteger(), nullable=True),
        _created_at_column(),
        _updated_at_column(),
        sa.ForeignKeyConstraint(
            ["title_id"], ["titles.id"], name="fk_movies__title_id__titles", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("title_id", name="pk_movies"),
        sa.CheckConstraint(
            "runtime_minutes IS NULL OR runtime_minutes > 0",
            name="ck_movies__runtime_minutes_positive",
        ),
        sa.CheckConstraint("budget IS NULL OR budget >= 0", name="ck_movies__budget_nonnegative"),
        sa.CheckConstraint(
            "revenue IS NULL OR revenue >= 0", name="ck_movies__revenue_nonnegative"
        ),
    )

    op.create_table(
        "tv_shows",
        sa.Column("title_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("last_air_date", sa.Date(), nullable=True),
        sa.Column("number_of_seasons", sa.Integer(), nullable=True),
        sa.Column("number_of_episodes", sa.Integer(), nullable=True),
        sa.Column("in_production", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        _created_at_column(),
        _updated_at_column(),
        sa.ForeignKeyConstraint(
            ["title_id"],
            ["titles.id"],
            name="fk_tv_shows__title_id__titles",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("title_id", name="pk_tv_shows"),
        sa.CheckConstraint(
            "number_of_seasons IS NULL OR number_of_seasons >= 0",
            name="ck_tv_shows__number_of_seasons_nonnegative",
        ),
        sa.CheckConstraint(
            "number_of_episodes IS NULL OR number_of_episodes >= 0",
            name="ck_tv_shows__number_of_episodes_nonnegative",
        ),
    )

    op.create_table(
        "title_translations",
        sa.Column("title_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("locale", sa.String(length=10), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("overview", sa.Text(), nullable=True),
        sa.Column("tagline", sa.String(length=500), nullable=True),
        sa.ForeignKeyConstraint(
            ["title_id"],
            ["titles.id"],
            name="fk_title_translations__title_id__titles",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("title_id", "locale", name="pk_title_translations"),
    )
    op.create_index(
        "ix_title_translations__locale_title",
        "title_translations",
        ["locale", "title"],
    )

    op.create_table(
        "genres",
        _id_column(),
        sa.Column("slug", sa.String(length=80), nullable=False),
        _created_at_column(),
        _updated_at_column(),
        sa.PrimaryKeyConstraint("id", name="pk_genres"),
        sa.UniqueConstraint("slug", name="uq_genres__slug"),
    )

    op.create_table(
        "genre_translations",
        sa.Column("genre_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("locale", sa.String(length=10), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.ForeignKeyConstraint(
            ["genre_id"],
            ["genres.id"],
            name="fk_genre_translations__genre_id__genres",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("genre_id", "locale", name="pk_genre_translations"),
    )
    op.create_index(
        "uq_genre_translations__locale_name_lower",
        "genre_translations",
        ["locale", sa.text("lower(name)")],
        unique=True,
    )

    op.create_table(
        "title_genres",
        sa.Column("title_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("genre_id", sa.Uuid(as_uuid=True), nullable=False),
        _created_at_column(),
        sa.ForeignKeyConstraint(
            ["title_id"],
            ["titles.id"],
            name="fk_title_genres__title_id__titles",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["genre_id"],
            ["genres.id"],
            name="fk_title_genres__genre_id__genres",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("title_id", "genre_id", name="pk_title_genres"),
    )
    op.create_index("ix_title_genres__genre_id", "title_genres", ["genre_id"])

    op.create_table(
        "people",
        _id_column(),
        sa.Column("slug", sa.String(length=160), nullable=False),
        sa.Column("original_name", sa.String(length=300), nullable=False),
        sa.Column("known_for_department", sa.String(length=32), nullable=True),
        sa.Column("birthday", sa.Date(), nullable=True),
        sa.Column("deathday", sa.Date(), nullable=True),
        sa.Column("place_of_birth", sa.String(length=255), nullable=True),
        sa.Column("profile_url", sa.Text(), nullable=True),
        sa.Column("popularity", sa.Numeric(10, 3), server_default=sa.text("0"), nullable=False),
        sa.Column("merged_into_person_id", sa.Uuid(as_uuid=True), nullable=True),
        _created_at_column(),
        _updated_at_column(),
        sa.ForeignKeyConstraint(
            ["merged_into_person_id"],
            ["people.id"],
            name="fk_people__merged_into_person_id__people",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_people"),
        sa.UniqueConstraint("slug", name="uq_people__slug"),
        sa.CheckConstraint("popularity >= 0", name="ck_people__popularity_nonnegative"),
        sa.CheckConstraint(
            "deathday IS NULL OR birthday IS NULL OR deathday >= birthday",
            name="ck_people__death_day_not_before_birth",
        ),
        sa.CheckConstraint(
            "merged_into_person_id IS NULL OR merged_into_person_id <> id",
            name="ck_people__merged_into_not_self",
        ),
    )
    op.create_index("ix_people__merged_into_person_id", "people", ["merged_into_person_id"])
    op.create_index("ix_people__original_name", "people", ["original_name"])

    op.create_table(
        "person_translations",
        sa.Column("person_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("locale", sa.String(length=10), nullable=False),
        sa.Column("name", sa.String(length=300), nullable=False),
        sa.Column("biography", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["person_id"],
            ["people.id"],
            name="fk_person_translations__person_id__people",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("person_id", "locale", name="pk_person_translations"),
    )

    op.create_table(
        "credits",
        _id_column(),
        sa.Column("title_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("person_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("credit_type", sa.String(length=8), nullable=False),
        sa.Column("character_name", sa.String(length=300), nullable=True),
        sa.Column("job", sa.String(length=100), nullable=True),
        sa.Column("department", sa.String(length=100), nullable=True),
        sa.Column("billing_order", sa.SmallInteger(), nullable=True),
        _created_at_column(),
        _updated_at_column(),
        sa.ForeignKeyConstraint(
            ["title_id"], ["titles.id"], name="fk_credits__title_id__titles", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["person_id"], ["people.id"], name="fk_credits__person_id__people", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_credits"),
        sa.CheckConstraint("credit_type IN ('cast', 'crew')", name="ck_credits__credit_type"),
        sa.CheckConstraint(
            "(credit_type = 'cast' AND job IS NULL) OR (credit_type = 'crew' AND job IS NOT NULL)",
            name="ck_credits__cast_or_crew_fields",
        ),
        sa.CheckConstraint(
            "billing_order IS NULL OR billing_order >= 0",
            name="ck_credits__billing_order_nonnegative",
        ),
    )
    op.create_index(
        "uq_credits__title_person_type_job_character",
        "credits",
        [
            "title_id",
            "person_id",
            "credit_type",
            sa.text("COALESCE(job, '')"),
            sa.text("COALESCE(character_name, '')"),
        ],
        unique=True,
    )
    op.create_index(
        "ix_credits__title_type_order",
        "credits",
        ["title_id", "credit_type", "billing_order"],
    )
    op.create_index("ix_credits__person_type", "credits", ["person_id", "credit_type"])

    op.create_table(
        "seasons",
        _id_column(),
        sa.Column("title_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("season_number", sa.Integer(), nullable=False),
        sa.Column("air_date", sa.Date(), nullable=True),
        sa.Column("episode_count", sa.Integer(), nullable=True),
        sa.Column("poster_url", sa.Text(), nullable=True),
        _created_at_column(),
        _updated_at_column(),
        sa.ForeignKeyConstraint(
            ["title_id"],
            ["tv_shows.title_id"],
            name="fk_seasons__title_id__tv_shows",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_seasons"),
        sa.UniqueConstraint("title_id", "season_number", name="uq_seasons__title_id_season_number"),
        sa.CheckConstraint("season_number >= 0", name="ck_seasons__season_number_nonnegative"),
        sa.CheckConstraint(
            "episode_count IS NULL OR episode_count >= 0",
            name="ck_seasons__episode_count_nonnegative",
        ),
    )

    op.create_table(
        "season_translations",
        sa.Column("season_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("locale", sa.String(length=10), nullable=False),
        sa.Column("name", sa.String(length=300), nullable=False),
        sa.Column("overview", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["season_id"],
            ["seasons.id"],
            name="fk_season_translations__season_id__seasons",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("season_id", "locale", name="pk_season_translations"),
    )

    op.create_table(
        "episodes",
        _id_column(),
        sa.Column("season_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("episode_number", sa.Integer(), nullable=False),
        sa.Column("air_date", sa.Date(), nullable=True),
        sa.Column("runtime_minutes", sa.Integer(), nullable=True),
        sa.Column("still_url", sa.Text(), nullable=True),
        _created_at_column(),
        _updated_at_column(),
        sa.ForeignKeyConstraint(
            ["season_id"],
            ["seasons.id"],
            name="fk_episodes__season_id__seasons",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_episodes"),
        sa.UniqueConstraint(
            "season_id", "episode_number", name="uq_episodes__season_id_episode_number"
        ),
        sa.CheckConstraint("episode_number >= 1", name="ck_episodes__episode_number_positive"),
        sa.CheckConstraint(
            "runtime_minutes IS NULL OR runtime_minutes > 0",
            name="ck_episodes__runtime_minutes_positive",
        ),
    )
    op.create_index("ix_episodes__season_id_air_date", "episodes", ["season_id", "air_date"])

    op.create_table(
        "episode_translations",
        sa.Column("episode_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("locale", sa.String(length=10), nullable=False),
        sa.Column("name", sa.String(length=300), nullable=False),
        sa.Column("overview", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["episode_id"],
            ["episodes.id"],
            name="fk_episode_translations__episode_id__episodes",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("episode_id", "locale", name="pk_episode_translations"),
    )

    op.create_table(
        "title_external_ids",
        _id_column(),
        sa.Column("title_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("media_type", sa.String(length=16), nullable=False),
        sa.Column("external_id", sa.String(length=191), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        _created_at_column(),
        sa.ForeignKeyConstraint(
            ["title_id"],
            ["titles.id"],
            name="fk_title_external_ids__title_id__titles",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_title_external_ids"),
        sa.UniqueConstraint(
            "provider",
            "media_type",
            "external_id",
            name="uq_title_external_ids__provider_media_type_external_id",
        ),
        sa.UniqueConstraint(
            "title_id",
            "provider",
            "media_type",
            name="uq_title_external_ids__title_id_provider_media_type",
        ),
        sa.CheckConstraint(
            "media_type IN ('movie', 'tv_show')",
            name="ck_title_external_ids__media_type",
        ),
    )

    op.create_table(
        "title_external_ratings",
        _id_column(),
        sa.Column("title_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("score", sa.Numeric(6, 3), nullable=False),
        sa.Column("max_score", sa.Numeric(6, 3), nullable=False),
        sa.Column("vote_count", sa.Integer(), nullable=True),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["title_id"],
            ["titles.id"],
            name="fk_title_external_ratings__title_id__titles",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_title_external_ratings"),
        sa.UniqueConstraint(
            "title_id",
            "provider",
            name="uq_title_external_ratings__title_id_provider",
        ),
        sa.CheckConstraint(
            "max_score > 0 AND score >= 0 AND score <= max_score",
            name="ck_title_external_ratings__score_range",
        ),
        sa.CheckConstraint(
            "vote_count IS NULL OR vote_count >= 0",
            name="ck_title_external_ratings__vote_count_nonnegative",
        ),
    )

    op.create_table(
        "title_videos",
        _id_column(),
        sa.Column("title_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("external_video_id", sa.String(length=128), nullable=False),
        sa.Column("video_type", sa.String(length=16), nullable=False),
        sa.Column("name", sa.String(length=300), nullable=True),
        sa.Column("language", sa.String(length=10), nullable=True),
        sa.Column("is_official", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("thumbnail_url", sa.Text(), nullable=True),
        _created_at_column(),
        sa.ForeignKeyConstraint(
            ["title_id"],
            ["titles.id"],
            name="fk_title_videos__title_id__titles",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_title_videos"),
        sa.UniqueConstraint(
            "provider",
            "external_video_id",
            name="uq_title_videos__provider_external_video_id",
        ),
        sa.CheckConstraint(
            "video_type IN ('trailer', 'teaser', 'clip', 'featurette', 'other')",
            name="ck_title_videos__video_type",
        ),
    )
    op.create_index(
        "ix_title_videos__title_id_video_type",
        "title_videos",
        ["title_id", "video_type"],
    )

    op.create_table(
        "catalog_sync_runs",
        _id_column(),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("job_type", sa.String(length=16), nullable=False),
        sa.Column(
            "status", sa.String(length=16), server_default=sa.text("'running'"), nullable=False
        ),
        sa.Column("cursor", sa.Text(), nullable=True),
        sa.Column("items_processed", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("items_created", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("items_updated", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("items_skipped", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("items_failed", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("error_summary", sa.String(length=2000), nullable=True),
        sa.Column("triggered_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["triggered_by_user_id"],
            ["users.id"],
            name="fk_catalog_sync_runs__triggered_by_user_id__users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_catalog_sync_runs"),
        sa.CheckConstraint(
            "job_type IN ('full', 'incremental', 'refresh')",
            name="ck_catalog_sync_runs__job_type",
        ),
        sa.CheckConstraint(
            "status IN ('running', 'succeeded', 'partial', 'failed')",
            name="ck_catalog_sync_runs__status",
        ),
        sa.CheckConstraint(
            "items_processed >= 0",
            name="ck_catalog_sync_runs__items_processed_nonnegative",
        ),
        sa.CheckConstraint(
            "items_created >= 0",
            name="ck_catalog_sync_runs__items_created_nonnegative",
        ),
        sa.CheckConstraint(
            "items_updated >= 0",
            name="ck_catalog_sync_runs__items_updated_nonnegative",
        ),
        sa.CheckConstraint(
            "items_skipped >= 0",
            name="ck_catalog_sync_runs__items_skipped_nonnegative",
        ),
        sa.CheckConstraint(
            "items_failed >= 0",
            name="ck_catalog_sync_runs__items_failed_nonnegative",
        ),
        sa.CheckConstraint(
            "finished_at IS NULL OR finished_at >= started_at",
            name="ck_catalog_sync_runs__finished_after_started",
        ),
    )
    op.create_index(
        "uq_catalog_sync_runs__provider_job_type_running",
        "catalog_sync_runs",
        ["provider", "job_type"],
        unique=True,
        postgresql_where=sa.text("status = 'running'"),
    )
    op.create_index(
        "ix_catalog_sync_runs__provider_started_at",
        "catalog_sync_runs",
        ["provider", sa.text("started_at DESC")],
    )
    op.create_index(
        "ix_catalog_sync_runs__status_running",
        "catalog_sync_runs",
        ["status"],
        postgresql_where=sa.text("status = 'running'"),
    )
    op.create_index(
        "ix_catalog_sync_runs__triggered_by_user_id",
        "catalog_sync_runs",
        ["triggered_by_user_id"],
    )

    op.create_table(
        "user_favorites",
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("title_id", sa.Uuid(as_uuid=True), nullable=False),
        _created_at_column(),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_user_favorites__user_id__users",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["title_id"],
            ["titles.id"],
            name="fk_user_favorites__title_id__titles",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", "title_id", name="pk_user_favorites"),
    )
    op.create_index(
        "ix_user_favorites__title_id_created_at",
        "user_favorites",
        ["title_id", sa.text("created_at DESC")],
    )
    op.create_index(
        "ix_user_favorites__user_id_created_at",
        "user_favorites",
        ["user_id", sa.text("created_at DESC")],
    )

    op.create_table(
        "user_favorite_genres",
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("genre_id", sa.Uuid(as_uuid=True), nullable=False),
        _created_at_column(),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_user_favorite_genres__user_id__users",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["genre_id"],
            ["genres.id"],
            name="fk_user_favorite_genres__genre_id__genres",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", "genre_id", name="pk_user_favorite_genres"),
    )
    op.create_index("ix_user_favorite_genres__genre_id", "user_favorite_genres", ["genre_id"])

    op.create_table(
        "user_favorite_people",
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("person_id", sa.Uuid(as_uuid=True), nullable=False),
        _created_at_column(),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_user_favorite_people__user_id__users",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["person_id"],
            ["people.id"],
            name="fk_user_favorite_people__person_id__people",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", "person_id", name="pk_user_favorite_people"),
    )
    op.create_index(
        "ix_user_favorite_people__person_id",
        "user_favorite_people",
        ["person_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_user_favorite_people__person_id", table_name="user_favorite_people")
    op.drop_table("user_favorite_people")

    op.drop_index("ix_user_favorite_genres__genre_id", table_name="user_favorite_genres")
    op.drop_table("user_favorite_genres")

    op.drop_index("ix_user_favorites__user_id_created_at", table_name="user_favorites")
    op.drop_index("ix_user_favorites__title_id_created_at", table_name="user_favorites")
    op.drop_table("user_favorites")

    op.drop_index(
        "ix_catalog_sync_runs__triggered_by_user_id",
        table_name="catalog_sync_runs",
    )
    op.drop_index("ix_catalog_sync_runs__status_running", table_name="catalog_sync_runs")
    op.drop_index(
        "ix_catalog_sync_runs__provider_started_at",
        table_name="catalog_sync_runs",
    )
    op.drop_index(
        "uq_catalog_sync_runs__provider_job_type_running",
        table_name="catalog_sync_runs",
    )
    op.drop_table("catalog_sync_runs")

    op.drop_index("ix_title_videos__title_id_video_type", table_name="title_videos")
    op.drop_table("title_videos")

    op.drop_table("title_external_ratings")

    op.drop_table("title_external_ids")

    op.drop_table("episode_translations")
    op.drop_index("ix_episodes__season_id_air_date", table_name="episodes")
    op.drop_table("episodes")

    op.drop_table("season_translations")
    op.drop_table("seasons")

    op.drop_index("ix_credits__person_type", table_name="credits")
    op.drop_index("ix_credits__title_type_order", table_name="credits")
    op.drop_index("uq_credits__title_person_type_job_character", table_name="credits")
    op.drop_table("credits")

    op.drop_table("person_translations")
    op.drop_index("ix_people__original_name", table_name="people")
    op.drop_index("ix_people__merged_into_person_id", table_name="people")
    op.drop_table("people")

    op.drop_index("ix_title_genres__genre_id", table_name="title_genres")
    op.drop_table("title_genres")

    op.drop_index("uq_genre_translations__locale_name_lower", table_name="genre_translations")
    op.drop_table("genre_translations")
    op.drop_table("genres")

    op.drop_index("ix_title_translations__locale_title", table_name="title_translations")
    op.drop_table("title_translations")

    op.drop_table("tv_shows")
    op.drop_table("movies")

    op.drop_index("ix_titles__merged_into_title_id", table_name="titles")
    op.drop_index("ix_titles__original_language", table_name="titles")
    op.drop_index("ix_titles__first_release_date", table_name="titles")
    op.drop_index("ix_titles__kind_popularity", table_name="titles")
    op.drop_table("titles")
