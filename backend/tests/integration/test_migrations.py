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
    "titles",
    "movies",
    "tv_shows",
    "title_translations",
    "genres",
    "genre_translations",
    "title_genres",
    "people",
    "person_translations",
    "credits",
    "seasons",
    "season_translations",
    "episodes",
    "episode_translations",
    "title_external_ids",
    "title_external_ratings",
    "title_videos",
    "catalog_sync_runs",
    "user_favorites",
    "user_favorite_genres",
    "user_favorite_people",
    "streaming_providers",
    "streaming_sources",
    "subtitles",
}
EXPECTED_INDEXES = {
    "uq_users__username_lower",
    "uq_users__email_lower",
    "ix_auth_sessions__user_active",
    "ix_auth_sessions__expires_at",
    "ix_audit_logs__actor_user_id_created_at",
    "ix_audit_logs__entity_type_entity_id_created_at",
    "ix_audit_logs__created_at",
    "ix_titles__kind_popularity",
    "ix_titles__first_release_date",
    "ix_titles__original_language",
    "ix_titles__merged_into_title_id",
    "ix_titles__original_title_fts",
    "ix_titles__original_title_trgm",
    "ix_title_translations__locale_title",
    "ix_title_translations__title_fts",
    "ix_title_translations__overview_fts",
    "ix_title_translations__title_trgm",
    "ix_people__original_name_fts",
    "ix_people__original_name_trgm",
    "ix_person_translations__name_fts",
    "ix_person_translations__name_trgm",
    "uq_genre_translations__locale_name_lower",
    "ix_title_genres__genre_id",
    "ix_people__merged_into_person_id",
    "ix_people__original_name",
    "uq_credits__title_person_type_job_character",
    "ix_credits__title_type_order",
    "ix_credits__person_type",
    "ix_episodes__season_id_air_date",
    "ix_title_videos__title_id_video_type",
    "uq_catalog_sync_runs__provider_job_type_running",
    "ix_catalog_sync_runs__provider_started_at",
    "ix_catalog_sync_runs__status_running",
    "ix_catalog_sync_runs__triggered_by_user_id",
    "ix_user_favorites__title_id_created_at",
    "ix_user_favorites__user_id_created_at",
    "ix_user_favorite_genres__genre_id",
    "ix_user_favorite_people__person_id",
    "ix_streaming_sources__title_region_offer",
    "ix_streaming_sources__provider_id",
    "ix_streaming_sources__season_id",
    "ix_streaming_sources__episode_id",
    "ix_subtitles__title_episode_language",
    "uq_streaming_providers__slug",
    "uq_streaming_sources__natural_key",
    "uq_subtitles__title_episode_language_label_source_url",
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
    "pk_titles",
    "pk_movies",
    "pk_tv_shows",
    "pk_title_translations",
    "pk_genres",
    "pk_genre_translations",
    "pk_title_genres",
    "pk_people",
    "pk_person_translations",
    "pk_credits",
    "pk_seasons",
    "pk_season_translations",
    "pk_episodes",
    "pk_episode_translations",
    "pk_title_external_ids",
    "pk_title_external_ratings",
    "pk_title_videos",
    "pk_catalog_sync_runs",
    "pk_user_favorites",
    "pk_user_favorite_genres",
    "pk_user_favorite_people",
    "uq_titles__slug",
    "uq_genres__slug",
    "uq_people__slug",
    "uq_seasons__title_id_season_number",
    "uq_episodes__season_id_episode_number",
    "uq_title_external_ids__provider_media_type_external_id",
    "uq_title_external_ids__title_id_provider_media_type",
    "uq_title_external_ratings__title_id_provider",
    "uq_title_videos__provider_external_video_id",
    "ck_titles__kind",
    "ck_titles__status",
    "ck_titles__popularity_nonnegative",
    "ck_titles__vote_average_range",
    "ck_titles__vote_count_nonnegative",
    "ck_titles__merged_into_not_self",
    "ck_movies__runtime_minutes_positive",
    "ck_movies__budget_nonnegative",
    "ck_movies__revenue_nonnegative",
    "ck_tv_shows__number_of_seasons_nonnegative",
    "ck_tv_shows__number_of_episodes_nonnegative",
    "ck_people__popularity_nonnegative",
    "ck_people__death_day_not_before_birth",
    "ck_people__merged_into_not_self",
    "ck_credits__credit_type",
    "ck_credits__cast_or_crew_fields",
    "ck_credits__billing_order_nonnegative",
    "ck_seasons__season_number_nonnegative",
    "ck_seasons__episode_count_nonnegative",
    "ck_episodes__episode_number_positive",
    "ck_episodes__runtime_minutes_positive",
    "ck_title_external_ids__media_type",
    "ck_title_external_ratings__score_range",
    "ck_title_external_ratings__vote_count_nonnegative",
    "ck_title_videos__video_type",
    "ck_catalog_sync_runs__job_type",
    "ck_catalog_sync_runs__status",
    "ck_catalog_sync_runs__items_processed_nonnegative",
    "ck_catalog_sync_runs__items_created_nonnegative",
    "ck_catalog_sync_runs__items_updated_nonnegative",
    "ck_catalog_sync_runs__items_skipped_nonnegative",
    "ck_catalog_sync_runs__items_failed_nonnegative",
    "ck_catalog_sync_runs__finished_after_started",
    "fk_titles__merged_into_title_id__titles",
    "fk_movies__title_id__titles",
    "fk_tv_shows__title_id__titles",
    "fk_title_translations__title_id__titles",
    "fk_genre_translations__genre_id__genres",
    "fk_title_genres__title_id__titles",
    "fk_title_genres__genre_id__genres",
    "fk_people__merged_into_person_id__people",
    "fk_person_translations__person_id__people",
    "fk_credits__title_id__titles",
    "fk_credits__person_id__people",
    "fk_seasons__title_id__tv_shows",
    "fk_season_translations__season_id__seasons",
    "fk_episodes__season_id__seasons",
    "fk_episode_translations__episode_id__episodes",
    "fk_title_external_ids__title_id__titles",
    "fk_title_external_ratings__title_id__titles",
    "fk_title_videos__title_id__titles",
    "fk_catalog_sync_runs__triggered_by_user_id__users",
    "fk_user_favorites__user_id__users",
    "fk_user_favorites__title_id__titles",
    "fk_user_favorite_genres__user_id__users",
    "fk_user_favorite_genres__genre_id__genres",
    "fk_user_favorite_people__user_id__users",
    "fk_user_favorite_people__person_id__people",
    "pk_streaming_providers",
    "pk_streaming_sources",
    "pk_subtitles",
    "uq_streaming_providers__slug",
    "uq_streaming_sources__natural_key",
    "uq_subtitles__title_episode_language_label_source_url",
    "ck_streaming_providers__integration_type",
    "ck_streaming_sources__offer_type",
    "ck_streaming_sources__quality",
    "ck_streaming_sources__region_format",
    "ck_streaming_sources__episode_requires_no_season",
    "ck_streaming_sources__availability_window",
    "ck_subtitles__format",
    "ck_subtitles__source",
    "fk_streaming_sources__provider_id__streaming_providers",
    "fk_streaming_sources__title_id__titles",
    "fk_streaming_sources__season_id__seasons",
    "fk_streaming_sources__episode_id__episodes",
    "fk_subtitles__title_id__titles",
    "fk_subtitles__episode_id__episodes",
    "fk_subtitles__uploaded_by_user_id__users",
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

    popularity_index = upgraded.indexes["ix_titles__kind_popularity"]
    assert "kind, popularity DESC" in popularity_index
    assert "WHERE (deleted_at IS NULL)" in popularity_index
    running_sync_index = upgraded.indexes["uq_catalog_sync_runs__provider_job_type_running"]
    assert "UNIQUE INDEX" in running_sync_index
    assert "WHERE (" in running_sync_index
    assert "status" in running_sync_index
    assert "'running'" in running_sync_index
    genre_name_index = upgraded.indexes["uq_genre_translations__locale_name_lower"]
    assert "UNIQUE INDEX" in genre_name_index
    assert "lower((name)::text)" in genre_name_index

    for search_index in (
        "ix_titles__original_title_fts",
        "ix_titles__original_title_trgm",
        "ix_title_translations__title_fts",
        "ix_title_translations__overview_fts",
        "ix_title_translations__title_trgm",
        "ix_people__original_name_fts",
        "ix_people__original_name_trgm",
        "ix_person_translations__name_fts",
        "ix_person_translations__name_trgm",
    ):
        assert "USING gin" in upgraded.indexes[search_index]
        assert "mh_search_normalize" in upgraded.indexes[search_index]
    assert "gin_trgm_ops" in upgraded.indexes["ix_titles__original_title_trgm"]
    assert "to_tsvector" in upgraded.indexes["ix_title_translations__title_fts"]

    streaming_offer_index = upgraded.indexes["ix_streaming_sources__title_region_offer"]
    assert "title_id, region, offer_type" in streaming_offer_index
    assert "WHERE is_active" in streaming_offer_index
    assert "WHERE (season_id IS NOT NULL)" in upgraded.indexes["ix_streaming_sources__season_id"]
    assert "WHERE (episode_id IS NOT NULL)" in upgraded.indexes["ix_streaming_sources__episode_id"]
    stream_source_unique = upgraded.indexes["uq_streaming_sources__natural_key"]
    assert "UNIQUE INDEX" in stream_source_unique
    assert "NULLS NOT DISTINCT" in stream_source_unique
    subtitle_unique = upgraded.indexes["uq_subtitles__title_episode_language_label_source_url"]
    assert "UNIQUE INDEX" in subtitle_unique
    assert "NULLS NOT DISTINCT" in subtitle_unique
