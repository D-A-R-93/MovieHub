from __future__ import annotations

import uuid
from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.config import Settings
from app.db.engine import create_database_engine
from app.db.session import create_session_factory
from app.integrations.provider import ProviderPayloadError, ProviderRequestError
from app.modules.catalog.sync import CatalogSyncService, JobType
from tests.integration.catalog_helpers import (
    FakeCatalogProvider,
    base_catalog_provider,
    breaking_bad_season_one,
    breaking_bad_title,
    fight_club_title,
)
from tests.integration.helpers import execute_sql, fetch_all, run_async

pytestmark = pytest.mark.integration


async def _run_sync_async(
    settings: Settings,
    provider: FakeCatalogProvider,
    job_type: JobType,
    *,
    triggered_by_user_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    engine = create_database_engine(settings)
    factory: async_sessionmaker[Any] = create_session_factory(engine)
    try:
        async with factory() as session:
            service = CatalogSyncService(session, settings)
            return await service.sync(
                provider,
                job_type,
                triggered_by_user_id=triggered_by_user_id,
            )
    finally:
        await engine.dispose()


def _run_sync(
    settings: Settings,
    provider: FakeCatalogProvider,
    job_type: JobType = "incremental",
    *,
    triggered_by_user_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    return run_async(
        _run_sync_async(
            settings,
            provider,
            job_type,
            triggered_by_user_id=triggered_by_user_id,
        )
    )


def test_incremental_sync_persists_normalized_catalog_and_is_idempotent(
    auth_settings: Settings,
) -> None:
    database_url = auth_settings.database_url
    provider = base_catalog_provider()

    result = _run_sync(auth_settings, provider, "incremental")
    assert result["status"] == "succeeded", result
    assert result["provider"] == "tmdb"
    assert result["job_type"] == "incremental"
    assert result["items_processed"] == 2
    assert result["items_created"] == 2
    assert result["items_updated"] == 0
    assert result["items_skipped"] == 0
    assert result["items_failed"] == 0
    assert result["error_summary"] is None
    assert result["run_id"] is not None
    assert provider.list_calls == [
        ("movie", "popular", 1),
        ("tv_show", "popular", 1),
    ]

    titles = fetch_all(
        database_url,
        "SELECT id, kind, slug, original_title, original_language, status, "
        "first_release_date, popularity, vote_average, vote_count, poster_url, "
        "merged_into_title_id, deleted_at FROM titles ORDER BY popularity DESC",
    )
    assert [row["kind"] for row in titles] == ["tv_show", "movie"]
    assert [row["slug"] for row in titles] == [
        "breaking-bad-tv-1399",
        "fight-club-movie-550",
    ]
    tv_row, movie_row = titles
    assert tv_row["original_title"] == "Breaking Bad"
    assert tv_row["status"] == "ended"
    assert str(tv_row["first_release_date"]) == "2008-01-20"
    assert str(tv_row["popularity"]) == "200.000"
    assert str(tv_row["vote_average"]) == "8.9"
    assert movie_row["status"] == "released"
    assert str(movie_row["first_release_date"]) == "1999-10-15"
    assert str(movie_row["popularity"]) == "100.500"
    assert str(movie_row["vote_average"]) == "8.4"
    assert movie_row["vote_count"] == 30000
    assert movie_row["poster_url"] == "https://image.tmdb.org/t/p/w500/fight-club.jpg"
    assert movie_row["merged_into_title_id"] is None
    assert movie_row["deleted_at"] is None

    movie_id = movie_row["id"]
    tv_id = tv_row["id"]
    movie_subtype = fetch_all(
        database_url,
        "SELECT runtime_minutes, budget, revenue FROM movies WHERE title_id = CAST(:id AS uuid)",
        {"id": movie_id},
    )
    assert movie_subtype == [{"runtime_minutes": 139, "budget": 63000000, "revenue": 101200000}]
    tv_subtype = fetch_all(
        database_url,
        "SELECT last_air_date, number_of_seasons, number_of_episodes, in_production "
        "FROM tv_shows WHERE title_id = CAST(:id AS uuid)",
        {"id": tv_id},
    )
    assert len(tv_subtype) == 1
    assert str(tv_subtype[0]["last_air_date"]) == "2013-09-29"
    assert tv_subtype[0]["number_of_seasons"] == 2
    assert tv_subtype[0]["number_of_episodes"] == 3
    assert tv_subtype[0]["in_production"] is False

    translations = fetch_all(
        database_url,
        "SELECT t.slug, tt.locale, tt.title, tt.overview, tt.tagline "
        "FROM title_translations tt JOIN titles t ON t.id = tt.title_id "
        "ORDER BY t.slug, tt.locale",
    )
    assert [(row["slug"], row["locale"]) for row in translations] == [
        ("breaking-bad-tv-1399", "en"),
        ("breaking-bad-tv-1399", "fa"),
        ("fight-club-movie-550", "en"),
        ("fight-club-movie-550", "fa"),
    ]
    fa_movie = next(
        row
        for row in translations
        if row["slug"] == "fight-club-movie-550" and row["locale"] == "fa"
    )
    assert fa_movie["title"] == "باشگاه مشت‌زنی"
    assert fa_movie["tagline"] == "شیطنت. هرج‌ومرج. صابون."

    genres = fetch_all(
        database_url,
        "SELECT g.slug, gt.locale, gt.name FROM genres g "
        "JOIN genre_translations gt ON gt.genre_id = g.id ORDER BY g.slug, gt.locale",
    )
    assert [(row["slug"], row["locale"], row["name"]) for row in genres] == [
        ("crime", "en", "Crime"),
        ("crime", "fa", "جنایی"),
        ("drama", "en", "Drama"),
        ("drama", "fa", "درام"),
        ("thriller", "en", "Thriller"),
        ("thriller", "fa", "دلهره‌آور"),
    ]
    title_genre_rows = fetch_all(
        database_url,
        "SELECT t.slug, g.slug AS genre_slug FROM title_genres tg "
        "JOIN titles t ON t.id = tg.title_id JOIN genres g ON g.id = tg.genre_id "
        "ORDER BY t.slug, g.slug",
    )
    assert [(row["slug"], row["genre_slug"]) for row in title_genre_rows] == [
        ("breaking-bad-tv-1399", "crime"),
        ("breaking-bad-tv-1399", "drama"),
        ("fight-club-movie-550", "drama"),
        ("fight-club-movie-550", "thriller"),
    ]

    people = fetch_all(database_url, "SELECT slug, original_name FROM people ORDER BY slug")
    assert people == [
        {"slug": "tmdb-person-1", "original_name": "Edward Norton"},
        {"slug": "tmdb-person-2", "original_name": "Brad Pitt"},
        {"slug": "tmdb-person-3", "original_name": "Bryan Cranston"},
        {"slug": "tmdb-person-4", "original_name": "David Fincher"},
        {"slug": "tmdb-person-5", "original_name": "Vince Gilligan"},
    ]
    credits = fetch_all(
        database_url,
        "SELECT t.slug, p.slug AS person_slug, c.credit_type, c.character_name, c.job, "
        "c.department, c.billing_order FROM credits c "
        "JOIN titles t ON t.id = c.title_id JOIN people p ON p.id = c.person_id "
        "ORDER BY t.slug, c.credit_type, c.billing_order NULLS LAST, p.slug",
    )
    assert [
        (
            row["slug"],
            row["person_slug"],
            row["credit_type"],
            row["character_name"],
            row["job"],
            row["billing_order"],
        )
        for row in credits
    ] == [
        ("breaking-bad-tv-1399", "tmdb-person-3", "cast", "Walter White", None, 0),
        ("breaking-bad-tv-1399", "tmdb-person-5", "crew", None, "Creator", None),
        ("fight-club-movie-550", "tmdb-person-1", "cast", "The Narrator", None, 0),
        ("fight-club-movie-550", "tmdb-person-2", "cast", "Tyler Durden", None, 1),
        ("fight-club-movie-550", "tmdb-person-4", "crew", None, "Director", None),
    ]

    videos = fetch_all(
        database_url,
        "SELECT t.slug, v.provider, v.external_video_id, v.video_type, v.name, v.language, "
        "v.is_official FROM title_videos v JOIN titles t ON t.id = v.title_id "
        "ORDER BY t.slug, v.external_video_id",
    )
    assert videos == [
        {
            "slug": "breaking-bad-tv-1399",
            "provider": "youtube",
            "external_video_id": "bbTRAILER01",
            "video_type": "teaser",
            "name": "Breaking Bad Teaser",
            "language": "en",
            "is_official": True,
        },
        {
            "slug": "fight-club-movie-550",
            "provider": "youtube",
            "external_video_id": "fcTRAILER01",
            "video_type": "trailer",
            "name": "Fight Club Trailer",
            "language": "en",
            "is_official": True,
        },
    ]

    external_ids = fetch_all(
        database_url,
        "SELECT t.slug, e.provider, e.media_type, e.external_id, e.source_url "
        "FROM title_external_ids e JOIN titles t ON t.id = e.title_id "
        "ORDER BY t.slug, e.provider",
    )
    assert external_ids == [
        {
            "slug": "breaking-bad-tv-1399",
            "provider": "imdb",
            "media_type": "tv_show",
            "external_id": "tt0903747",
            "source_url": "https://www.imdb.com/title/tt0903747/",
        },
        {
            "slug": "breaking-bad-tv-1399",
            "provider": "tmdb",
            "media_type": "tv_show",
            "external_id": "1399",
            "source_url": "https://www.themoviedb.org/tv/1399",
        },
        {
            "slug": "fight-club-movie-550",
            "provider": "imdb",
            "media_type": "movie",
            "external_id": "tt0137523",
            "source_url": "https://www.imdb.com/title/tt0137523/",
        },
        {
            "slug": "fight-club-movie-550",
            "provider": "tmdb",
            "media_type": "movie",
            "external_id": "550",
            "source_url": "https://www.themoviedb.org/movie/550",
        },
    ]
    ratings = fetch_all(
        database_url,
        "SELECT t.slug, r.provider, r.score, r.max_score, r.vote_count, r.source_url "
        "FROM title_external_ratings r JOIN titles t ON t.id = r.title_id "
        "ORDER BY t.slug",
    )
    assert [
        (
            row["slug"],
            row["provider"],
            str(row["score"]),
            str(row["max_score"]),
            row["vote_count"],
            row["source_url"],
        )
        for row in ratings
    ] == [
        (
            "breaking-bad-tv-1399",
            "tmdb",
            "8.900",
            "10.000",
            12000,
            "https://www.themoviedb.org/tv/1399",
        ),
        (
            "fight-club-movie-550",
            "tmdb",
            "8.400",
            "10.000",
            30000,
            "https://www.themoviedb.org/movie/550",
        ),
    ]

    seasons = fetch_all(
        database_url,
        "SELECT s.season_number, s.episode_count, s.air_date, st.locale, st.name "
        "FROM seasons s LEFT JOIN season_translations st ON st.season_id = s.id "
        "WHERE s.season_number = 1 ORDER BY s.season_number, st.locale",
    )
    assert [(row["season_number"], row["locale"], row["name"]) for row in seasons] == [
        (1, "en", "Season 1"),
        (1, "fa", "فصل اول"),
    ]
    season_number_two = fetch_all(
        database_url,
        "SELECT season_number, episode_count, air_date FROM seasons WHERE season_number = 2",
    )
    assert season_number_two == [
        {"season_number": 2, "episode_count": 1, "air_date": date(2009, 3, 8)}
    ]
    episodes = fetch_all(
        database_url,
        "SELECT s.season_number, e.episode_number, e.runtime_minutes, et.locale, et.name "
        "FROM episodes e JOIN seasons s ON s.id = e.season_id "
        "LEFT JOIN episode_translations et ON et.episode_id = e.id "
        "ORDER BY s.season_number, e.episode_number, et.locale",
    )
    assert [
        (row["season_number"], row["episode_number"], row["locale"], row["name"])
        for row in episodes
    ] == [
        (1, 1, "en", "Pilot"),
        (1, 1, "fa", "قسمت آزمایشی"),
        (1, 2, "en", "Cat's in the Bag..."),
        (2, 1, "en", "Seven Thirty-Seven"),
    ]

    runs = fetch_all(
        database_url,
        "SELECT provider, job_type, status, items_processed, items_created, items_updated, "
        "items_skipped, items_failed, error_summary, finished_at FROM catalog_sync_runs",
    )
    assert len(runs) == 1
    assert runs[0]["provider"] == "tmdb"
    assert runs[0]["job_type"] == "incremental"
    assert runs[0]["status"] == "succeeded"
    assert runs[0]["items_processed"] == 2
    assert runs[0]["items_created"] == 2
    assert runs[0]["items_updated"] == 0
    assert runs[0]["items_skipped"] == 0
    assert runs[0]["items_failed"] == 0
    assert runs[0]["error_summary"] is None
    assert runs[0]["finished_at"] is not None

    provider.add_title(
        fight_club_title(
            original_title="Fight Club Remastered",
            vote_count=30001,
            popularity=Decimal("101.250"),
        )
    )
    second = _run_sync(auth_settings, provider, "incremental")
    assert second["status"] == "succeeded", second
    assert second["items_processed"] == 2
    assert second["items_created"] == 0
    assert second["items_updated"] == 2
    assert second["items_skipped"] == 0
    assert second["items_failed"] == 0

    titles_after = fetch_all(
        database_url,
        "SELECT slug, original_title, vote_count, popularity FROM titles ORDER BY kind",
    )
    assert titles_after == [
        {
            "slug": "fight-club-movie-550",
            "original_title": "Fight Club Remastered",
            "vote_count": 30001,
            "popularity": Decimal("101.250"),
        },
        {
            "slug": "breaking-bad-tv-1399",
            "original_title": "Breaking Bad",
            "vote_count": 12000,
            "popularity": Decimal("200.000"),
        },
    ]
    counts = fetch_all(
        database_url,
        "SELECT (SELECT count(*) FROM titles) AS titles, "
        "(SELECT count(*) FROM credits) AS credits, "
        "(SELECT count(*) FROM genres) AS genres, "
        "(SELECT count(*) FROM title_videos) AS videos, "
        "(SELECT count(*) FROM seasons) AS seasons, "
        "(SELECT count(*) FROM episodes) AS episodes, "
        "(SELECT count(*) FROM title_external_ids) AS external_ids",
    )
    assert counts == [
        {
            "titles": 2,
            "credits": 5,
            "genres": 3,
            "videos": 2,
            "seasons": 2,
            "episodes": 3,
            "external_ids": 4,
        }
    ]
    run_rows = fetch_all(
        database_url,
        "SELECT status, items_created, items_updated FROM catalog_sync_runs ORDER BY started_at",
    )
    assert run_rows == [
        {"status": "succeeded", "items_created": 2, "items_updated": 0},
        {"status": "succeeded", "items_created": 0, "items_updated": 2},
    ]


def test_refresh_job_reuses_stored_provider_ids_without_lists(
    auth_settings: Settings,
) -> None:
    database_url = auth_settings.database_url
    provider = base_catalog_provider()
    initial = _run_sync(auth_settings, provider, "incremental")
    assert initial["status"] == "succeeded"

    provider = base_catalog_provider()
    provider.list_calls.clear()
    provider.add_title(
        fight_club_title(
            original_title="Fight Club Refreshed",
            vote_count=31000,
            popularity=Decimal("111.000"),
            runtime_minutes=140,
        )
    )
    provider.add_title(breaking_bad_title(vote_count=12500, popularity=Decimal("210.000")))

    refreshed = _run_sync(auth_settings, provider, "refresh")
    assert refreshed["status"] == "succeeded", refreshed
    assert refreshed["job_type"] == "refresh"
    assert refreshed["items_processed"] == 2
    assert refreshed["items_created"] == 0
    assert refreshed["items_updated"] == 2
    assert refreshed["items_skipped"] == 0
    assert refreshed["items_failed"] == 0
    assert provider.list_calls == []
    assert set(provider.title_calls) == {
        ("movie", "550"),
        ("tv_show", "1399"),
    }

    titles = fetch_all(
        database_url,
        "SELECT slug, original_title, vote_count, popularity FROM titles ORDER BY kind",
    )
    assert [(row["slug"], row["original_title"], row["vote_count"]) for row in titles] == [
        ("fight-club-movie-550", "Fight Club Refreshed", 31000),
        ("breaking-bad-tv-1399", "Breaking Bad", 12500),
    ]
    movie = fetch_all(database_url, "SELECT runtime_minutes FROM movies")
    assert movie == [{"runtime_minutes": 140}]
    runs = fetch_all(
        database_url,
        "SELECT job_type, status, items_updated FROM catalog_sync_runs ORDER BY started_at",
    )
    assert runs[-1] == {"job_type": "refresh", "status": "succeeded", "items_updated": 2}


def test_missing_provider_configuration_returns_not_configured_without_side_effects(
    auth_settings: Settings,
) -> None:
    provider = FakeCatalogProvider(configured=False)
    result = _run_sync(auth_settings, provider, "incremental")

    assert result["status"] == "not_configured"
    assert result["run_id"] is None
    assert "TMDB_API_KEY" in result["message"]
    assert provider.list_calls == []
    assert provider.title_calls == []
    assert fetch_all(auth_settings.database_url, "SELECT id FROM catalog_sync_runs") == []
    assert fetch_all(auth_settings.database_url, "SELECT id FROM titles") == []


def test_partial_failure_records_sanitized_error_and_keeps_successful_items(
    auth_settings: Settings,
) -> None:
    database_url = auth_settings.database_url
    provider = FakeCatalogProvider()
    provider.set_list("movie", "popular", ["550", "999"])
    provider.set_list("tv_show", "popular", [])
    provider.add_title(fight_club_title())
    provider.fail_titles[("movie", "999")] = ProviderPayloadError(
        "TMDB response did not match expected shape"
    )

    result = _run_sync(auth_settings, provider, "incremental")

    assert result["status"] == "partial", result
    assert result["items_processed"] == 2
    assert result["items_created"] == 1
    assert result["items_updated"] == 0
    assert result["items_skipped"] == 0
    assert result["items_failed"] == 1
    summary = result["error_summary"]
    assert summary is not None
    assert "movie:999 invalid_payload" in summary
    assert "TMDB response did not match expected shape" in summary
    assert len(summary) <= 2000
    assert len(fetch_all(database_url, "SELECT id FROM titles")) == 1
    run = fetch_all(
        database_url,
        "SELECT status, items_processed, items_created, items_failed, error_summary "
        "FROM catalog_sync_runs",
    )
    assert run[0]["status"] == "partial"
    assert run[0]["items_processed"] == 2
    assert run[0]["items_created"] == 1
    assert run[0]["items_failed"] == 1
    assert "movie:999 invalid_payload" in run[0]["error_summary"]


def test_source_list_failure_marks_run_failed_without_fabricating_titles(
    auth_settings: Settings,
) -> None:
    provider = FakeCatalogProvider()
    provider.fail_lists[("movie", "popular", 1)] = ProviderRequestError(
        "TMDB request failed after HTTP 503."
    )

    result = _run_sync(auth_settings, provider, "incremental")

    assert result["status"] == "failed", result
    assert result["items_processed"] == 0
    assert result["items_created"] == 0
    assert result["items_failed"] == 0
    assert result["error_summary"] is not None
    assert "request_failed" in result["error_summary"]
    assert fetch_all(auth_settings.database_url, "SELECT id FROM titles") == []
    run = fetch_all(
        auth_settings.database_url,
        "SELECT status, items_processed, error_summary FROM catalog_sync_runs",
    )
    assert run[0]["status"] == "failed"
    assert run[0]["items_processed"] == 0
    assert "request_failed" in run[0]["error_summary"]


def test_invalid_reference_is_skipped_and_run_is_not_reported_as_success(
    auth_settings: Settings,
) -> None:
    provider = FakeCatalogProvider()
    provider.set_list("movie", "popular", ["not-a-number"])
    provider.set_list("tv_show", "popular", [])

    result = _run_sync(auth_settings, provider, "incremental")

    assert result["status"] == "failed"
    assert result["items_processed"] == 1
    assert result["items_skipped"] == 1
    assert result["items_failed"] == 0
    assert result["error_summary"] is not None
    assert "invalid reference" in result["error_summary"]


def test_concurrent_same_provider_and_job_type_is_rejected(
    auth_settings: Settings,
) -> None:
    database_url = auth_settings.database_url
    execute_sql(
        database_url,
        "INSERT INTO catalog_sync_runs (id, provider, job_type, status, started_at) "
        "VALUES (gen_random_uuid(), 'tmdb', 'incremental', 'running', now())",
    )
    provider = base_catalog_provider()

    result = _run_sync(auth_settings, provider, "incremental")

    assert result["status"] == "already_running"
    assert result["run_id"] is None
    assert provider.list_calls == []
    assert provider.title_calls == []
    runs = fetch_all(database_url, "SELECT status FROM catalog_sync_runs")
    assert runs == [{"status": "running"}]


def test_new_tv_show_with_only_existing_genres_and_people_persists_seasons(
    auth_settings: Settings,
) -> None:
    database_url = auth_settings.database_url
    seed_result = _run_sync(auth_settings, base_catalog_provider(), "incremental")
    assert seed_result["status"] == "succeeded", seed_result

    # Reuse the already-synced Drama/Crime genres and Bryan Cranston so no
    # intermediate statement flushes the pending tv_shows subtype row before
    # the first season insert. Season rows reference tv_shows.title_id.
    base_show = breaking_bad_title()
    shared_credit = base_show.credits[0]
    second_show = replace(
        base_show,
        external_id="4242",
        original_title="Second Show",
        translations=(),
        credits=(shared_credit,),
        videos=(),
        imdb_id=None,
        seasons=base_show.seasons[:1],
    )
    provider = FakeCatalogProvider()
    provider.set_list("tv_show", "popular", ["4242"])
    provider.set_list("tv_show", "top_rated", ["4242"])
    provider.add_title(second_show)
    provider.add_season(breaking_bad_season_one(), external_id="4242")

    result = _run_sync(auth_settings, provider, "incremental")

    assert result["status"] == "succeeded", result
    assert result["items_created"] == 1
    assert result["items_failed"] == 0
    rows = fetch_all(
        database_url,
        "SELECT t.slug, s.season_number FROM seasons s "
        "JOIN titles t ON t.id = s.title_id WHERE t.slug = 'second-show-tv-4242'",
    )
    assert rows == [{"slug": "second-show-tv-4242", "season_number": 1}]
