from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.config import Settings
from app.db.engine import create_database_engine
from app.db.session import create_session_factory
from app.integrations.provider import (
    ProviderCredit,
    ProviderTitleTranslation,
)
from app.modules.catalog.pagination import encode_cursor
from app.modules.catalog.sync import CatalogSyncService
from tests.integration.catalog_helpers import (
    PERSON_NORTON,
    base_catalog_provider,
    simple_movie,
)
from tests.integration.helpers import execute_sql, run_async

pytestmark = pytest.mark.integration

CACHE_CONTROL = "public, max-age=60"


def _catalog_provider() -> Any:
    provider = base_catalog_provider()
    provider.set_list("movie", "popular", ["550", "901", "902", "903"])
    provider.add_title(
        simple_movie(
            "901",
            original_title="Kimi no Na wa",
            original_language="ja",
            translations=(
                ProviderTitleTranslation(
                    locale="ja",
                    title="君の名は。",
                    overview="ژاپنی overview",
                    tagline=None,
                ),
                ProviderTitleTranslation(
                    locale="en",
                    title="Your Name",
                    overview="English overview",
                    tagline=None,
                ),
            ),
            popularity=Decimal("90.000"),
            credits=(
                ProviderCredit(
                    person_external_id=PERSON_NORTON,
                    name="Edward Norton",
                    known_for_department="Acting",
                    profile_url="https://image.tmdb.org/t/p/w185/norton.jpg",
                    popularity=Decimal("20.000"),
                    credit_type="crew",
                    character_name=None,
                    job="Producer",
                    department="Production",
                    billing_order=None,
                ),
            ),
        )
    )
    provider.add_title(
        simple_movie(
            "902",
            original_title="Amélie",
            original_language="fr",
            popularity=Decimal("80.000"),
        )
    )
    provider.add_title(
        simple_movie(
            "903",
            original_title="Original Three",
            original_language="fr",
            translations=(
                ProviderTitleTranslation(
                    locale="de",
                    title="Drei",
                    overview="Deutsch overview",
                    tagline=None,
                ),
            ),
            popularity=Decimal("70.000"),
        )
    )
    return provider


async def _sync_async(settings: Settings, provider: Any) -> None:
    engine = create_database_engine(settings)
    factory: async_sessionmaker[Any] = create_session_factory(engine)
    try:
        async with factory() as session:
            service = CatalogSyncService(session, settings)
            result = await service.sync(provider, "incremental")
            assert result["status"] == "succeeded", result
    finally:
        await engine.dispose()


def _seed(settings: Settings) -> None:
    run_async(_sync_async(settings, _catalog_provider()))


def _assert_error(
    response: Any,
    *,
    status_code: int,
    code: str,
    message: str | None = None,
) -> None:
    assert response.status_code == status_code, response.text
    body = response.json()
    assert body["error"]["code"] == code
    assert body["error"]["message"]
    if message is not None:
        assert body["error"]["message"] == message
    assert body["error"]["request_id"]
    assert response.headers["cache-control"] == "no-store"


def _titles_by_slug(client: TestClient) -> dict[str, dict[str, Any]]:
    response = client.get("/api/v1/titles", params={"locale": "en", "limit": 100})
    assert response.status_code == 200, response.text
    return {item["slug"]: item for item in response.json()["items"]}


def _people_by_slug(client: TestClient) -> dict[str, dict[str, Any]]:
    response = client.get("/api/v1/people", params={"locale": "en", "limit": 100})
    assert response.status_code == 200, response.text
    return {item["slug"]: item for item in response.json()["items"]}


def test_title_listing_localization_fallback_and_pagination(
    auth_settings: Settings,
    api_client: TestClient,
) -> None:
    _seed(auth_settings)

    first = api_client.get("/api/v1/titles", params={"locale": "fa", "limit": 2})
    assert first.status_code == 200, first.text
    assert first.headers["cache-control"] == CACHE_CONTROL
    body = first.json()
    assert [item["slug"] for item in body["items"]] == [
        "breaking-bad-tv-1399",
        "fight-club-movie-550",
    ]
    breaking_bad = body["items"][0]
    assert breaking_bad["kind"] == "tv_show"
    assert breaking_bad["title"] == "بریکینگ بد"
    assert breaking_bad["original_title"] == "Breaking Bad"
    assert breaking_bad["original_language"] == "en"
    assert breaking_bad["localized_locale"] == "fa"
    assert breaking_bad["overview"] == "یک معلم شیمی به تولید مواد مخدر روی می‌آورد."
    assert breaking_bad["tagline"] == "اسم من را به یاد داشته باش."
    assert breaking_bad["popularity"] == 200.0
    assert breaking_bad["vote_average"] == 8.9
    assert breaking_bad["vote_count"] == 12000
    assert breaking_bad["first_release_date"] == "2008-01-20"
    assert breaking_bad["poster_url"] == "https://image.tmdb.org/t/p/w500/breaking-bad.jpg"
    fight_club = body["items"][1]
    assert fight_club["title"] == "باشگاه مشت‌زنی"
    assert fight_club["localized_locale"] == "fa"
    assert body["next_cursor"] is not None

    second = api_client.get(
        "/api/v1/titles",
        params={"locale": "fa", "limit": 2, "cursor": body["next_cursor"]},
    )
    assert second.status_code == 200, second.text
    assert [item["slug"] for item in second.json()["items"]] == [
        "kimi-no-na-wa-movie-901",
        "amelie-movie-902",
    ]
    your_name, amelie = second.json()["items"]
    # Requested fa is missing; original language ja wins over en.
    assert your_name["title"] == "君の名は。"
    assert your_name["localized_locale"] == "ja"
    # No translations at all: source original title with original language locale.
    assert amelie["title"] == "Amélie"
    assert amelie["overview"] is None
    assert amelie["localized_locale"] == "fr"
    assert second.json()["next_cursor"] is not None

    third = api_client.get(
        "/api/v1/titles",
        params={"locale": "fa", "limit": 2, "cursor": second.json()["next_cursor"]},
    )
    assert third.status_code == 200, third.text
    third_items = third.json()["items"]
    assert [item["slug"] for item in third_items] == ["original-three-movie-903"]
    # fa/fr/en are missing; any remaining translation (sorted) is used.
    assert third_items[0]["title"] == "Drei"
    assert third_items[0]["localized_locale"] == "de"
    assert third.json()["next_cursor"] is None

    collected = body["items"] + second.json()["items"] + third_items
    assert len({item["id"] for item in collected}) == 5

    english = api_client.get("/api/v1/titles", params={"locale": "en", "limit": 5})
    assert english.status_code == 200, english.text
    english_items = {item["slug"]: item for item in english.json()["items"]}
    assert english_items["breaking-bad-tv-1399"]["title"] == "Breaking Bad"
    assert english_items["breaking-bad-tv-1399"]["localized_locale"] == "en"
    assert english_items["fight-club-movie-550"]["title"] == "Fight Club"
    assert english_items["fight-club-movie-550"]["localized_locale"] == "en"
    assert english_items["kimi-no-na-wa-movie-901"]["title"] == "Your Name"
    assert english_items["kimi-no-na-wa-movie-901"]["localized_locale"] == "en"
    assert english_items["amelie-movie-902"]["title"] == "Amélie"
    assert english_items["amelie-movie-902"]["localized_locale"] == "fr"
    assert english_items["original-three-movie-903"]["title"] == "Drei"
    assert english_items["original-three-movie-903"]["localized_locale"] == "de"

    movies = api_client.get("/api/v1/movies", params={"locale": "en", "limit": 100})
    assert movies.status_code == 200, movies.text
    movie_items = movies.json()["items"]
    assert len(movie_items) == 4
    assert all(item["kind"] == "movie" for item in movie_items)
    tv_shows = api_client.get("/api/v1/tv-shows", params={"locale": "fa", "limit": 100})
    assert tv_shows.status_code == 200, tv_shows.text
    assert [item["slug"] for item in tv_shows.json()["items"]] == ["breaking-bad-tv-1399"]


def test_title_details_kind_routes_and_not_found(
    auth_settings: Settings,
    api_client: TestClient,
) -> None:
    _seed(auth_settings)
    titles = _titles_by_slug(api_client)
    fight_club = titles["fight-club-movie-550"]
    breaking_bad = titles["breaking-bad-tv-1399"]
    assert fight_club["slug"] == "fight-club-movie-550"

    detail = api_client.get(
        "/api/v1/titles/fight-club-movie-550",
        params={"locale": "fa"},
    )
    assert detail.status_code == 200, detail.text
    assert detail.headers["cache-control"] == CACHE_CONTROL
    body = detail.json()
    assert body["id"] == fight_club["id"]
    assert body["kind"] == "movie"
    assert body["title"] == "باشگاه مشت‌زنی"
    assert body["localized_locale"] == "fa"
    assert [genre["slug"] for genre in body["genres"]] == ["drama", "thriller"]
    assert [genre["name"] for genre in body["genres"]] == ["درام", "دلهره‌آور"]
    assert all(genre["localized_locale"] == "fa" for genre in body["genres"])
    assert body["tv_show"] is None
    assert body["movie"] == {
        "runtime_minutes": 139,
        "budget": 63000000,
        "revenue": 101200000,
    }

    by_uuid = api_client.get(f"/api/v1/movies/{fight_club['id']}", params={"locale": "en"})
    assert by_uuid.status_code == 200, by_uuid.text
    english_detail = by_uuid.json()
    assert english_detail["title"] == "Fight Club"
    assert [genre["name"] for genre in english_detail["genres"]] == ["Drama", "Thriller"]

    tv_detail = api_client.get(
        "/api/v1/tv-shows/breaking-bad-tv-1399",
        params={"locale": "fa"},
    )
    assert tv_detail.status_code == 200, tv_detail.text
    tv_body = tv_detail.json()
    assert tv_body["movie"] is None
    assert tv_body["tv_show"] == {
        "last_air_date": "2013-09-29",
        "number_of_seasons": 2,
        "number_of_episodes": 3,
        "in_production": False,
    }

    wrong_movie = api_client.get(f"/api/v1/movies/{breaking_bad['id']}")
    _assert_error(wrong_movie, status_code=404, code="not_found", message="Movie not found.")
    wrong_tv = api_client.get(f"/api/v1/tv-shows/{fight_club['id']}")
    _assert_error(wrong_tv, status_code=404, code="not_found", message="TV show not found.")
    missing = api_client.get("/api/v1/titles/does-not-exist")
    _assert_error(missing, status_code=404, code="not_found", message="Title not found.")
    missing_uuid = api_client.get(f"/api/v1/titles/{uuid.uuid4()}")
    _assert_error(missing_uuid, status_code=404, code="not_found", message="Title not found.")

    deleted_id = str(uuid.uuid4())
    execute_sql(
        auth_settings.database_url,
        "INSERT INTO titles (id, kind, slug, original_title, original_language, deleted_at) "
        "VALUES (CAST(:id AS uuid), 'movie', 'deleted-movie', 'Deleted', 'en', now())",
        {"id": deleted_id},
    )
    deleted = api_client.get(f"/api/v1/titles/{deleted_id}")
    _assert_error(deleted, status_code=404, code="not_found", message="Title not found.")

    alias_id = str(uuid.uuid4())
    execute_sql(
        auth_settings.database_url,
        "INSERT INTO titles (id, kind, slug, original_title, original_language, "
        "merged_into_title_id) VALUES (CAST(:id AS uuid), 'movie', 'alias-movie', 'Alias', "
        "'en', CAST(:target AS uuid))",
        {"id": alias_id, "target": fight_club["id"]},
    )
    alias_by_uuid = api_client.get(f"/api/v1/titles/{alias_id}", params={"locale": "en"})
    assert alias_by_uuid.status_code == 200, alias_by_uuid.text
    assert alias_by_uuid.json()["id"] == fight_club["id"]
    assert alias_by_uuid.json()["slug"] == "fight-club-movie-550"
    alias_by_slug = api_client.get("/api/v1/movies/alias-movie", params={"locale": "fa"})
    assert alias_by_slug.status_code == 200, alias_by_slug.text
    assert alias_by_slug.json()["id"] == fight_club["id"]
    assert alias_by_slug.json()["title"] == "باشگاه مشت‌زنی"

    after_alias = _titles_by_slug(api_client)
    assert "alias-movie" not in after_alias
    assert "deleted-movie" not in after_alias


def test_seasons_episodes_and_translation_fallbacks(
    auth_settings: Settings,
    api_client: TestClient,
) -> None:
    _seed(auth_settings)
    titles = _titles_by_slug(api_client)
    tv_id = titles["breaking-bad-tv-1399"]["id"]
    movie_id = titles["fight-club-movie-550"]["id"]

    seasons_first = api_client.get(
        f"/api/v1/tv-shows/{tv_id}/seasons",
        params={"locale": "fa", "limit": 1},
    )
    assert seasons_first.status_code == 200, seasons_first.text
    assert seasons_first.headers["cache-control"] == CACHE_CONTROL
    season_one = seasons_first.json()["items"][0]
    assert season_one["season_number"] == 1
    assert season_one["name"] == "فصل اول"
    assert season_one["overview"] == "فصل نخست."
    assert season_one["localized_locale"] == "fa"
    assert season_one["episode_count"] == 2
    assert season_one["title_id"] == tv_id
    assert season_one["poster_url"] == "https://image.tmdb.org/t/p/w500/bb-s1.jpg"
    assert seasons_first.json()["next_cursor"] is not None

    seasons_second = api_client.get(
        f"/api/v1/tv-shows/{tv_id}/seasons",
        params={
            "locale": "fa",
            "limit": 1,
            "cursor": seasons_first.json()["next_cursor"],
        },
    )
    assert seasons_second.status_code == 200, seasons_second.text
    season_two = seasons_second.json()["items"][0]
    assert season_two["season_number"] == 2
    assert season_two["name"] == "Season 2"
    assert season_two["overview"] is None
    assert season_two["localized_locale"] == "en"
    assert season_two["episode_count"] == 1
    assert seasons_second.json()["next_cursor"] is None

    season_one_detail = api_client.get(
        f"/api/v1/seasons/{season_one['id']}",
        params={"locale": "en"},
    )
    assert season_one_detail.status_code == 200, season_one_detail.text
    assert season_one_detail.json()["name"] == "Season 1"
    season_two_detail = api_client.get(
        f"/api/v1/seasons/{season_two['id']}",
        params={"locale": "fa"},
    )
    assert season_two_detail.status_code == 200, season_two_detail.text
    assert season_two_detail.json()["name"] == "Season 2"
    assert season_two_detail.json()["localized_locale"] == "en"

    episodes_first = api_client.get(
        f"/api/v1/seasons/{season_one['id']}/episodes",
        params={"locale": "fa", "limit": 1},
    )
    assert episodes_first.status_code == 200, episodes_first.text
    episode_one = episodes_first.json()["items"][0]
    assert episode_one["episode_number"] == 1
    assert episode_one["season_number"] == 1
    assert episode_one["name"] == "قسمت آزمایشی"
    assert episode_one["overview"] == "والتر وایت تشخیص بیماری می‌گیرد."
    assert episode_one["localized_locale"] == "fa"
    assert episode_one["air_date"] == "2008-01-20"
    assert episode_one["runtime_minutes"] == 58
    assert episode_one["title_id"] == tv_id
    assert episode_one["season_id"] == season_one["id"]
    assert episodes_first.json()["next_cursor"] is not None

    episodes_second = api_client.get(
        f"/api/v1/seasons/{season_one['id']}/episodes",
        params={
            "locale": "fa",
            "limit": 1,
            "cursor": episodes_first.json()["next_cursor"],
        },
    )
    assert episodes_second.status_code == 200, episodes_second.text
    episode_two = episodes_second.json()["items"][0]
    assert episode_two["episode_number"] == 2
    assert episode_two["name"] == "Cat's in the Bag..."
    assert episode_two["localized_locale"] == "en"
    assert episode_two["air_date"] == "2008-01-27"
    assert episode_two["runtime_minutes"] == 48
    assert episode_two["still_url"] is None
    assert episodes_second.json()["next_cursor"] is None

    episode_detail = api_client.get(
        f"/api/v1/episodes/{episode_one['id']}",
        params={"locale": "fa"},
    )
    assert episode_detail.status_code == 200, episode_detail.text
    assert episode_detail.json()["name"] == "قسمت آزمایشی"
    assert episode_detail.json()["season_number"] == 1
    assert episode_detail.json()["title_id"] == tv_id
    assert episode_detail.json()["season_id"] == season_one["id"]

    season_two_episodes = api_client.get(
        f"/api/v1/seasons/{season_two['id']}/episodes",
        params={"locale": "en"},
    )
    assert season_two_episodes.status_code == 200, season_two_episodes.text
    assert [item["name"] for item in season_two_episodes.json()["items"]] == ["Seven Thirty-Seven"]

    missing_season = api_client.get(f"/api/v1/seasons/{uuid.uuid4()}")
    _assert_error(missing_season, status_code=404, code="not_found")
    missing_season_episodes = api_client.get(f"/api/v1/seasons/{uuid.uuid4()}/episodes")
    _assert_error(missing_season_episodes, status_code=404, code="not_found")
    missing_episode = api_client.get(f"/api/v1/episodes/{uuid.uuid4()}")
    _assert_error(missing_episode, status_code=404, code="not_found")
    movie_seasons = api_client.get(f"/api/v1/tv-shows/{movie_id}/seasons")
    _assert_error(
        movie_seasons,
        status_code=404,
        code="not_found",
        message="TV show not found.",
    )


def test_credits_people_and_person_alias_resolution(
    auth_settings: Settings,
    api_client: TestClient,
) -> None:
    _seed(auth_settings)
    execute_sql(
        auth_settings.database_url,
        "INSERT INTO person_translations (person_id, locale, name, biography) "
        "SELECT id, 'fa', 'ادوارد نورتون', 'بیوگرافی فارسی' FROM people "
        "WHERE slug = 'tmdb-person-1'",
    )
    titles = _titles_by_slug(api_client)
    fight_club = titles["fight-club-movie-550"]
    your_name = titles["kimi-no-na-wa-movie-901"]

    credits_first = api_client.get(
        f"/api/v1/titles/{fight_club['id']}/credits",
        params={"locale": "fa", "limit": 2},
    )
    assert credits_first.status_code == 200, credits_first.text
    assert credits_first.headers["cache-control"] == CACHE_CONTROL
    first_items = credits_first.json()["items"]
    assert [item["credit_type"] for item in first_items] == ["cast", "cast"]
    assert first_items[0]["person"]["name"] == "ادوارد نورتون"
    assert first_items[0]["person"]["localized_locale"] == "fa"
    assert first_items[0]["character_name"] == "The Narrator"
    assert first_items[0]["billing_order"] == 0
    assert first_items[0]["job"] is None
    assert first_items[0]["department"] is None
    assert first_items[1]["person"]["name"] == "Brad Pitt"
    assert first_items[1]["person"]["localized_locale"] == "und"
    assert first_items[1]["character_name"] == "Tyler Durden"
    assert first_items[1]["billing_order"] == 1
    assert credits_first.json()["next_cursor"] is not None

    credits_second = api_client.get(
        f"/api/v1/titles/{fight_club['id']}/credits",
        params={
            "locale": "en",
            "limit": 10,
            "cursor": credits_first.json()["next_cursor"],
        },
    )
    assert credits_second.status_code == 200, credits_second.text
    crew_items = credits_second.json()["items"]
    assert len(crew_items) == 1
    crew = crew_items[0]
    assert crew["credit_type"] == "crew"
    assert crew["job"] == "Director"
    assert crew["department"] == "Directing"
    assert crew["character_name"] is None
    assert crew["billing_order"] is None
    assert crew["person"]["name"] == "David Fincher"
    assert credits_second.json()["next_cursor"] is None

    person_detail = api_client.get(
        "/api/v1/people/tmdb-person-1",
        params={"locale": "fa"},
    )
    assert person_detail.status_code == 200, person_detail.text
    person_body = person_detail.json()
    assert person_body["name"] == "ادوارد نورتون"
    assert person_body["original_name"] == "Edward Norton"
    assert person_body["localized_locale"] == "fa"
    assert person_body["biography"] == "بیوگرافی فارسی"
    assert person_body["known_for_department"] == "Acting"
    assert person_body["profile_url"] == "https://image.tmdb.org/t/p/w185/norton.jpg"
    assert person_body["popularity"] == 20.0
    assert person_body["birthday"] is None
    assert person_body["deathday"] is None
    assert person_body["place_of_birth"] is None

    # English is missing, so the documented fallback order (requested ->
    # original -> en -> fa -> any) picks the Persian translation.
    person_english = api_client.get(
        "/api/v1/people/tmdb-person-1",
        params={"locale": "en"},
    )
    assert person_english.status_code == 200, person_english.text
    assert person_english.json()["name"] == "ادوارد نورتون"
    assert person_english.json()["localized_locale"] == "fa"
    assert person_english.json()["biography"] == "بیوگرافی فارسی"

    person_untranslated = api_client.get(
        "/api/v1/people/tmdb-person-2",
        params={"locale": "fa"},
    )
    assert person_untranslated.status_code == 200, person_untranslated.text
    assert person_untranslated.json()["name"] == "Brad Pitt"
    assert person_untranslated.json()["original_name"] == "Brad Pitt"
    assert person_untranslated.json()["localized_locale"] == "und"
    assert person_untranslated.json()["biography"] is None

    person_credits_first = api_client.get(
        "/api/v1/people/tmdb-person-1/credits",
        params={"locale": "fa", "limit": 1},
    )
    assert person_credits_first.status_code == 200, person_credits_first.text
    first_credit = person_credits_first.json()["items"][0]
    assert first_credit["credit_type"] == "cast"
    assert first_credit["title"]["id"] == fight_club["id"]
    assert first_credit["title"]["title"] == "باشگاه مشت‌زنی"
    assert first_credit["title"]["localized_locale"] == "fa"
    assert person_credits_first.json()["next_cursor"] is not None

    person_credits_second = api_client.get(
        "/api/v1/people/tmdb-person-1/credits",
        params={
            "locale": "fa",
            "limit": 10,
            "cursor": person_credits_first.json()["next_cursor"],
        },
    )
    assert person_credits_second.status_code == 200, person_credits_second.text
    second_credit_items = person_credits_second.json()["items"]
    assert len(second_credit_items) == 1
    assert second_credit_items[0]["credit_type"] == "crew"
    assert second_credit_items[0]["job"] == "Producer"
    assert second_credit_items[0]["title"]["id"] == your_name["id"]
    assert second_credit_items[0]["title"]["title"] == "君の名は。"
    assert second_credit_items[0]["title"]["localized_locale"] == "ja"
    assert person_credits_second.json()["next_cursor"] is None

    people_first = api_client.get("/api/v1/people", params={"locale": "fa", "limit": 2})
    assert people_first.status_code == 200, people_first.text
    people_first_items = people_first.json()["items"]
    assert [item["name"] for item in people_first_items] == ["Brad Pitt", "Bryan Cranston"]
    assert people_first.json()["next_cursor"] is not None

    people_second = api_client.get(
        "/api/v1/people",
        params={"locale": "fa", "limit": 2, "cursor": people_first.json()["next_cursor"]},
    )
    assert people_second.status_code == 200, people_second.text
    people_second_items = people_second.json()["items"]
    assert [item["name"] for item in people_second_items] == [
        "ادوارد نورتون",
        "David Fincher",
    ]
    assert people_second_items[0]["localized_locale"] == "fa"
    assert people_second.json()["next_cursor"] is not None

    people_third = api_client.get(
        "/api/v1/people",
        params={"locale": "fa", "limit": 2, "cursor": people_second.json()["next_cursor"]},
    )
    assert people_third.status_code == 200, people_third.text
    assert [item["name"] for item in people_third.json()["items"]] == ["Vince Gilligan"]
    assert people_third.json()["next_cursor"] is None
    all_ids = [
        item["id"]
        for item in people_first_items + people_second_items + people_third.json()["items"]
    ]
    assert len(set(all_ids)) == 5

    norton_id = next(
        item["id"]
        for item in people_second_items + people_first_items
        if item["slug"] == "tmdb-person-1"
    )
    alias_id = str(uuid.uuid4())
    execute_sql(
        auth_settings.database_url,
        "INSERT INTO people (id, slug, original_name, merged_into_person_id) "
        "VALUES (CAST(:id AS uuid), 'alias-person', 'Alias Person', CAST(:target AS uuid))",
        {"id": alias_id, "target": norton_id},
    )
    alias_detail = api_client.get(f"/api/v1/people/{alias_id}", params={"locale": "fa"})
    assert alias_detail.status_code == 200, alias_detail.text
    assert alias_detail.json()["id"] == norton_id
    assert alias_detail.json()["name"] == "ادوارد نورتون"
    alias_by_slug = api_client.get("/api/v1/people/alias-person", params={"locale": "fa"})
    assert alias_by_slug.status_code == 200, alias_by_slug.text
    assert alias_by_slug.json()["id"] == norton_id
    people_after_alias = _people_by_slug(api_client)
    assert "alias-person" not in people_after_alias
    assert len(people_after_alias) == 5

    missing_person = api_client.get("/api/v1/people/missing-person")
    _assert_error(missing_person, status_code=404, code="not_found", message="Person not found.")


def test_genres_listing_pagination_and_detail(
    auth_settings: Settings,
    api_client: TestClient,
) -> None:
    _seed(auth_settings)

    first = api_client.get("/api/v1/genres", params={"locale": "fa", "limit": 1})
    assert first.status_code == 200, first.text
    assert first.headers["cache-control"] == CACHE_CONTROL
    first_items = first.json()["items"]
    assert [item["slug"] for item in first_items] == ["crime"]
    assert first_items[0]["name"] == "جنایی"
    assert first_items[0]["localized_locale"] == "fa"
    assert first.json()["next_cursor"] is not None

    second = api_client.get(
        "/api/v1/genres",
        params={"locale": "fa", "limit": 1, "cursor": first.json()["next_cursor"]},
    )
    assert second.status_code == 200, second.text
    assert [item["slug"] for item in second.json()["items"]] == ["drama"]
    assert second.json()["items"][0]["name"] == "درام"
    assert second.json()["next_cursor"] is not None

    third = api_client.get(
        "/api/v1/genres",
        params={"locale": "fa", "limit": 1, "cursor": second.json()["next_cursor"]},
    )
    assert third.status_code == 200, third.text
    assert [item["slug"] for item in third.json()["items"]] == ["thriller"]
    assert third.json()["items"][0]["name"] == "دلهره‌آور"
    assert third.json()["next_cursor"] is None

    english = api_client.get("/api/v1/genres", params={"locale": "en", "limit": 10})
    assert english.status_code == 200, english.text
    assert [(item["slug"], item["name"]) for item in english.json()["items"]] == [
        ("crime", "Crime"),
        ("drama", "Drama"),
        ("thriller", "Thriller"),
    ]
    drama = next(item for item in english.json()["items"] if item["slug"] == "drama")

    by_slug = api_client.get("/api/v1/genres/drama", params={"locale": "fa"})
    assert by_slug.status_code == 200, by_slug.text
    assert by_slug.json()["name"] == "درام"
    assert by_slug.json()["localized_locale"] == "fa"
    assert by_slug.json()["id"] == drama["id"]
    by_id = api_client.get(f"/api/v1/genres/{drama['id']}", params={"locale": "en"})
    assert by_id.status_code == 200, by_id.text
    assert by_id.json()["name"] == "Drama"
    missing = api_client.get("/api/v1/genres/unknown-genre")
    _assert_error(missing, status_code=404, code="not_found", message="Genre not found.")


def test_title_external_ratings_and_videos(
    auth_settings: Settings,
    api_client: TestClient,
) -> None:
    _seed(auth_settings)
    titles = _titles_by_slug(api_client)
    fight_club_id = titles["fight-club-movie-550"]["id"]

    ratings = api_client.get(f"/api/v1/titles/{fight_club_id}/external-ratings")
    assert ratings.status_code == 200, ratings.text
    assert ratings.headers["cache-control"] == CACHE_CONTROL
    rating_body = ratings.json()
    assert rating_body["next_cursor"] is None
    assert len(rating_body["items"]) == 1
    rating = rating_body["items"][0]
    assert rating["provider"] == "tmdb"
    assert rating["score"] == 8.4
    assert rating["max_score"] == 10.0
    assert rating["vote_count"] == 30000
    assert rating["source_url"] == "https://www.themoviedb.org/movie/550"
    assert rating["fetched_at"] is not None

    videos = api_client.get(f"/api/v1/titles/{fight_club_id}/videos")
    assert videos.status_code == 200, videos.text
    assert videos.headers["cache-control"] == CACHE_CONTROL
    video_body = videos.json()
    assert video_body["next_cursor"] is None
    assert [item["external_video_id"] for item in video_body["items"]] == ["fcTRAILER01"]
    video = video_body["items"][0]
    assert video["provider"] == "youtube"
    assert video["video_type"] == "trailer"
    assert video["name"] == "Fight Club Trailer"
    assert video["language"] == "en"
    assert video["is_official"] is True
    assert video["thumbnail_url"] is None
    assert video["published_at"] is not None

    missing = api_client.get(f"/api/v1/titles/{uuid.uuid4()}/external-ratings")
    _assert_error(missing, status_code=404, code="not_found", message="Title not found.")
    missing_videos = api_client.get(f"/api/v1/titles/{uuid.uuid4()}/videos")
    _assert_error(missing_videos, status_code=404, code="not_found", message="Title not found.")


def test_invalid_cursors_and_query_validation(
    auth_settings: Settings,
    api_client: TestClient,
) -> None:
    _seed(auth_settings)
    titles = _titles_by_slug(api_client)
    tv_id = titles["breaking-bad-tv-1399"]["id"]
    fight_club_id = titles["fight-club-movie-550"]["id"]

    seasons = api_client.get(f"/api/v1/tv-shows/{tv_id}/seasons")
    assert seasons.status_code == 200, seasons.text
    season_id = seasons.json()["items"][0]["id"]
    episodes = api_client.get(f"/api/v1/seasons/{season_id}/episodes")
    assert episodes.status_code == 200, episodes.text

    pages = [
        "/api/v1/titles",
        "/api/v1/movies",
        "/api/v1/tv-shows",
        "/api/v1/genres",
        "/api/v1/people",
        f"/api/v1/titles/{fight_club_id}/credits",
        "/api/v1/people/tmdb-person-1/credits",
        f"/api/v1/titles/{fight_club_id}/external-ratings",
        f"/api/v1/titles/{fight_club_id}/videos",
        f"/api/v1/tv-shows/{tv_id}/seasons",
        f"/api/v1/seasons/{season_id}/episodes",
    ]
    missing_fields_cursor = encode_cursor({"unexpected": "value"})
    for path in pages:
        bad = api_client.get(path, params={"cursor": "not-a-valid-cursor"})
        _assert_error(bad, status_code=400, code="invalid_cursor")
        bad_payload = api_client.get(path, params={"cursor": missing_fields_cursor})
        _assert_error(bad_payload, status_code=400, code="invalid_cursor")

    bad_credit_cursor = encode_cursor({"ct": "invalid", "o": 0, "id": str(uuid.uuid4())})
    bad_credit = api_client.get(
        f"/api/v1/titles/{fight_club_id}/credits",
        params={"cursor": bad_credit_cursor},
    )
    _assert_error(bad_credit, status_code=400, code="invalid_cursor")

    for params in (
        {"limit": 0},
        {"limit": 101},
        {"locale": "de"},
    ):
        response = api_client.get("/api/v1/titles", params=params)
        _assert_error(response, status_code=422, code="validation_error")
    bad_limit = api_client.get(f"/api/v1/tv-shows/{tv_id}/seasons", params={"limit": 101})
    _assert_error(bad_limit, status_code=422, code="validation_error")
    bad_uuid = api_client.get("/api/v1/seasons/not-a-uuid")
    _assert_error(bad_uuid, status_code=422, code="validation_error")
    bad_episode_uuid = api_client.get("/api/v1/episodes/not-a-uuid")
    _assert_error(bad_episode_uuid, status_code=422, code="validation_error")
