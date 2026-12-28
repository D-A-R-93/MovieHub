from __future__ import annotations

import math
import time
import uuid
from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.config import Settings
from app.db.engine import create_database_engine
from app.db.session import create_session_factory
from app.integrations.provider import (
    ProviderGenre,
    ProviderTitleTranslation,
)
from app.modules.catalog.pagination import encode_cursor
from app.modules.catalog.search import normalize_search_text
from app.modules.catalog.sync import CatalogSyncService
from tests.integration.catalog_helpers import (
    base_catalog_provider,
    simple_movie,
)
from tests.integration.helpers import execute_sql, fetch_all, run_async

pytestmark = pytest.mark.integration

CACHE_CONTROL = "public, max-age=60"

ALL_TITLE_SLUGS_BY_POPULARITY = [
    "breaking-bad-tv-1399",
    "fight-club-movie-550",
    "amelie-movie-701",
    "artificial-intelligence-movie-704",
    "star-movie-702",
    "star-child-movie-707",
    "distant-movie-703",
    "the-undated-movie-705",
]

ALL_TITLE_SLUGS_BY_RATING = [
    "breaking-bad-tv-1399",
    "fight-club-movie-550",
    "amelie-movie-701",
    "artificial-intelligence-movie-704",
    "star-child-movie-707",
    "star-movie-702",
    "distant-movie-703",
    "the-undated-movie-705",
]

ALL_TITLE_SLUGS_BY_RELEASE_DATE = [
    "star-child-movie-707",
    "artificial-intelligence-movie-704",
    "distant-movie-703",
    "star-movie-702",
    "breaking-bad-tv-1399",
    "amelie-movie-701",
    "fight-club-movie-550",
    "the-undated-movie-705",
]


def _search_provider() -> Any:
    provider = base_catalog_provider()
    provider.set_list(
        "movie",
        "popular",
        ["550", "701", "702", "703", "704", "705", "707"],
    )
    provider.add_title(
        replace(
            simple_movie(
                "701",
                original_title="Amélie",
                original_language="fr",
                translations=(
                    ProviderTitleTranslation(
                        locale="en",
                        title="Amelie",
                        overview="A shy Parisian waitress discovers a hidden box.",
                        tagline=None,
                    ),
                ),
                popularity=Decimal("80.000"),
            ),
            vote_average=Decimal("8.3"),
            vote_count=5000,
            first_release_date=date(2001, 4, 25),
            genres=(ProviderGenre(external_id="10749", name="Romance"),),
        )
    )
    provider.add_title(
        replace(
            simple_movie(
                "702",
                original_title="Star",
                original_language="en",
                translations=(
                    ProviderTitleTranslation(
                        locale="en",
                        title="Star",
                        overview="A quiet drama about a rising star.",
                        tagline=None,
                    ),
                ),
                popularity=Decimal("50.000"),
            ),
            vote_average=Decimal("7.5"),
            vote_count=2000,
            first_release_date=date(2010, 6, 1),
            genres=(ProviderGenre(external_id="18", name="Drama"),),
        )
    )
    provider.add_title(
        replace(
            simple_movie(
                "703",
                original_title="Distant",
                original_language="en",
                translations=(
                    ProviderTitleTranslation(
                        locale="en",
                        title="Distant",
                        overview="A journey toward a distant star.",
                        tagline=None,
                    ),
                ),
                popularity=Decimal("40.000"),
            ),
            vote_average=Decimal("7.2"),
            vote_count=1000,
            first_release_date=date(2012, 3, 3),
            genres=(ProviderGenre(external_id="18", name="Drama"),),
        )
    )
    provider.add_title(
        replace(
            simple_movie(
                "704",
                original_title="Artificial Intelligence",
                original_language="en",
                translations=(
                    ProviderTitleTranslation(
                        locale="en",
                        title="Artificial Intelligence",
                        overview="A thoughtful story about intelligent machines.",
                        tagline=None,
                    ),
                    ProviderTitleTranslation(
                        locale="fa",
                        title="هُوش مصنوعي",
                        overview="داستانی دربارهٔ ماشین‌ها.",  # noqa: RUF001
                        tagline=None,
                    ),
                ),
                popularity=Decimal("60.000"),
            ),
            vote_average=Decimal("8.0"),
            vote_count=3000,
            first_release_date=date(2015, 7, 4),
            genres=(ProviderGenre(external_id="878", name="Science Fiction"),),
        )
    )
    provider.add_title(
        replace(
            simple_movie(
                "705",
                original_title="The Undated",
                original_language="en",
                translations=(
                    ProviderTitleTranslation(
                        locale="en",
                        title="The Undated",
                        overview="A story without a release date.",
                        tagline=None,
                    ),
                ),
                popularity=Decimal("30.000"),
            ),
            vote_average=Decimal("6.0"),
            vote_count=100,
            first_release_date=None,
        )
    )
    provider.add_title(
        replace(
            simple_movie(
                "707",
                original_title="Star Child",
                original_language="en",
                translations=(
                    ProviderTitleTranslation(
                        locale="en",
                        title="Star Child",
                        overview="A child born among the stars.",
                        tagline=None,
                    ),
                ),
                popularity=Decimal("45.000"),
            ),
            vote_average=Decimal("7.8"),
            vote_count=1500,
            first_release_date=date(2018, 9, 9),
            genres=(ProviderGenre(external_id="878", name="Science Fiction"),),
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
    run_async(_sync_async(settings, _search_provider()))


def _assert_error(
    response: Any,
    *,
    status_code: int,
    code: str,
    message: str | None = None,
) -> dict[str, Any]:
    assert response.status_code == status_code, response.text
    body = response.json()
    assert body["error"]["code"] == code
    assert body["error"]["message"]
    if message is not None:
        assert body["error"]["message"] == message
    assert body["error"]["request_id"]
    assert response.headers["cache-control"] == "no-store"
    return body


def _get_ok(
    client: TestClient,
    path: str,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    response = client.get(path, params=params)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == CACHE_CONTROL
    body: dict[str, Any] = response.json()
    return body


def _collect(
    client: TestClient,
    path: str,
    params: dict[str, Any] | None = None,
    *,
    page_size: int = 2,
) -> tuple[list[dict[str, Any]], list[str]]:
    current = {**(params or {}), "limit": page_size}
    items: list[dict[str, Any]] = []
    cursors: list[str] = []
    for _ in range(20):
        body = _get_ok(client, path, current)
        items.extend(body["items"])
        cursor = body["next_cursor"]
        if cursor is None:
            return items, cursors
        cursors.append(cursor)
        current = {**current, "cursor": cursor}
    raise AssertionError("Pagination did not terminate.")


def _slugs(body: dict[str, Any]) -> list[str]:
    return [item["slug"] for item in body["items"]]


def test_database_and_python_normalization_match(
    auth_settings: Settings,
) -> None:
    samples = [
        "  هُوش مصنوعي  ",
        "Amélie",
        "AMÉLIE",
        "مشت‌زنی",
        "مـشت",
        "كيف الحالة",
        "أإآىئٱؤء",
        "A\t B\n C",
        "  ",
        "!!",
    ]
    for sample in samples:
        rows = fetch_all(
            auth_settings.database_url,
            "SELECT mh_search_normalize(:value) AS normalized",
            {"value": sample},
        )
        assert rows[0]["normalized"] == normalize_search_text(sample), sample


def test_search_relevance_localization_and_empty_queries(
    auth_settings: Settings,
    api_client: TestClient,
) -> None:
    _seed(auth_settings)

    first_page = _get_ok(
        api_client,
        "/api/v1/search",
        {"q": "star", "locale": "en", "limit": 2},
    )
    assert _slugs(first_page) == ["star-movie-702", "star-child-movie-707"]
    assert first_page["next_cursor"] is not None
    remaining = _get_ok(
        api_client,
        "/api/v1/search",
        {
            "q": "star",
            "locale": "en",
            "limit": 2,
            "cursor": first_page["next_cursor"],
        },
    )
    assert _slugs(remaining) == ["distant-movie-703"]
    assert remaining["next_cursor"] is None
    all_star = _collect(
        api_client,
        "/api/v1/search",
        {"q": "STAR", "locale": "en"},
        page_size=1,
    )
    assert [item["slug"] for item in all_star[0]] == [
        "star-movie-702",
        "star-child-movie-707",
        "distant-movie-703",
    ]
    assert len(all_star[1]) == 2

    for query in ("amelie", "Amelie", "AMÉLIE", "Amélie"):
        body = _get_ok(
            api_client,
            "/api/v1/search",
            {"q": query, "locale": "en"},
        )
        assert _slugs(body) == ["amelie-movie-701"], query
        assert body["items"][0]["title"] == "Amelie"
        assert body["items"][0]["localized_locale"] == "en"

    persian = _get_ok(
        api_client,
        "/api/v1/search",
        {"q": "هوش مصنوعی", "locale": "fa"},
    )
    assert _slugs(persian) == ["artificial-intelligence-movie-704"]
    assert persian["items"][0]["title"] == "هُوش مصنوعي"
    assert persian["items"][0]["localized_locale"] == "fa"
    with_diacritics = _get_ok(
        api_client,
        "/api/v1/search",
        {"q": "هُوش مصنوعي", "locale": "fa"},
    )
    assert _slugs(with_diacritics) == ["artificial-intelligence-movie-704"]

    persian_fight = _get_ok(
        api_client,
        "/api/v1/search",
        {"q": "Fight Club", "locale": "fa"},
    )
    assert _slugs(persian_fight) == ["fight-club-movie-550"]
    assert persian_fight["items"][0]["title"] == "باشگاه مشت‌زنی"
    assert persian_fight["items"][0]["localized_locale"] == "fa"

    fallback = _get_ok(
        api_client,
        "/api/v1/search",
        {"q": "amelie", "locale": "fa"},
    )
    assert _slugs(fallback) == ["amelie-movie-701"]
    assert fallback["items"][0]["title"] == "Amelie"
    assert fallback["items"][0]["localized_locale"] == "en"

    filtered = _get_ok(
        api_client,
        "/api/v1/search",
        {
            "q": "star",
            "locale": "en",
            "genre": "drama",
            "sort": "release_date",
        },
    )
    assert _slugs(filtered) == ["distant-movie-703", "star-movie-702"]

    combined = _get_ok(
        api_client,
        "/api/v1/search",
        {
            "q": "star",
            "locale": "en",
            "kind": "movie",
            "year_from": 2010,
            "year_to": 2012,
            "min_rating": 7.5,
            "language": "EN",
        },
    )
    assert _slugs(combined) == ["star-movie-702"]

    tv_only = _get_ok(
        api_client,
        "/api/v1/search",
        {"q": "breaking", "locale": "en", "kind": "tv_show"},
    )
    assert _slugs(tv_only) == ["breaking-bad-tv-1399"]
    wrong_kind = _get_ok(
        api_client,
        "/api/v1/search",
        {"q": "fight", "locale": "en", "kind": "tv_show"},
    )
    assert wrong_kind["items"] == []

    by_rating = _collect(
        api_client,
        "/api/v1/search",
        {"q": "star", "locale": "en", "sort": "rating"},
        page_size=1,
    )
    assert [item["slug"] for item in by_rating[0]] == [
        "star-child-movie-707",
        "star-movie-702",
        "distant-movie-703",
    ]
    by_popularity = _collect(
        api_client,
        "/api/v1/search",
        {"q": "star", "locale": "en", "sort": "popularity"},
        page_size=1,
    )
    assert [item["slug"] for item in by_popularity[0]] == [
        "star-movie-702",
        "star-child-movie-707",
        "distant-movie-703",
    ]

    for query in (
        "zzzznonexistent",
        "!!!",
        "   ",
        "' OR 1=1; --",
        "%",
        "_",
        "\\",
    ):
        empty = _get_ok(
            api_client,
            "/api/v1/search",
            {"q": query, "locale": "en"},
        )
        assert empty["items"] == [], query
        assert empty["next_cursor"] is None
    intact = _get_ok(
        api_client,
        "/api/v1/titles",
        {"locale": "en", "limit": 100},
    )
    assert len(intact["items"]) == len(ALL_TITLE_SLUGS_BY_POPULARITY)

    _assert_error(
        api_client.get("/api/v1/search", params={"locale": "en"}),
        status_code=422,
        code="validation_error",
    )
    _assert_error(
        api_client.get("/api/v1/search", params={"q": "", "locale": "en"}),
        status_code=422,
        code="validation_error",
    )
    _assert_error(
        api_client.get("/api/v1/search", params={"q": "x" * 201, "locale": "en"}),
        status_code=422,
        code="validation_error",
    )
    blank_bad_range = api_client.get(
        "/api/v1/search",
        params={"q": "   ", "year_from": 2020, "year_to": 2010},
    )
    blank_bad_range_error = _assert_error(
        blank_bad_range,
        status_code=422,
        code="validation_error",
        message="Request validation failed.",
    )
    assert blank_bad_range_error["error"]["details"] == [
        {
            "location": "query.year_from",
            "message": "year_from must be less than or equal to year_to",
            "type": "value_error",
        }
    ]


def test_title_filters_sorts_and_validation(
    auth_settings: Settings,
    api_client: TestClient,
) -> None:
    _seed(auth_settings)

    popular = _collect(
        api_client,
        "/api/v1/titles",
        {"locale": "en", "sort": "popularity"},
        page_size=3,
    )
    assert [item["slug"] for item in popular[0]] == ALL_TITLE_SLUGS_BY_POPULARITY
    assert len(popular[1]) == 2

    rating = _collect(
        api_client,
        "/api/v1/titles",
        {"locale": "en", "sort": "rating"},
        page_size=2,
    )
    assert [item["slug"] for item in rating[0]] == ALL_TITLE_SLUGS_BY_RATING
    assert len(rating[1]) == 3

    release = _collect(
        api_client,
        "/api/v1/titles",
        {"locale": "en", "sort": "release_date"},
        page_size=2,
    )
    assert [item["slug"] for item in release[0]] == ALL_TITLE_SLUGS_BY_RELEASE_DATE
    assert len(release[1]) == 3
    assert release[0][-1]["slug"] == "the-undated-movie-705"
    assert release[0][-1]["first_release_date"] is None

    movies = _get_ok(
        api_client,
        "/api/v1/movies",
        {"locale": "en", "limit": 100},
    )
    assert [item["slug"] for item in movies["items"]] == (ALL_TITLE_SLUGS_BY_POPULARITY[1:])
    tv_shows = _get_ok(
        api_client,
        "/api/v1/tv-shows",
        {"locale": "en", "limit": 100},
    )
    assert _slugs(tv_shows) == ["breaking-bad-tv-1399"]

    genres = _get_ok(
        api_client,
        "/api/v1/genres",
        {"locale": "en", "limit": 100},
    )
    genre_ids = {item["slug"]: item["id"] for item in genres["items"]}
    drama_movies = _get_ok(
        api_client,
        "/api/v1/movies",
        {"locale": "en", "genre": "drama", "limit": 100},
    )
    assert _slugs(drama_movies) == [
        "fight-club-movie-550",
        "star-movie-702",
        "distant-movie-703",
    ]
    romance_by_uuid = _get_ok(
        api_client,
        "/api/v1/titles",
        {
            "locale": "en",
            "genre": genre_ids["romance"],
            "limit": 100,
        },
    )
    assert _slugs(romance_by_uuid) == ["amelie-movie-701"]
    unknown_genre = _get_ok(
        api_client,
        "/api/v1/titles",
        {"locale": "en", "genre": "does-not-exist", "limit": 100},
    )
    assert unknown_genre["items"] == []
    assert unknown_genre["next_cursor"] is None

    year_window = _get_ok(
        api_client,
        "/api/v1/titles",
        {
            "locale": "en",
            "year_from": 2001,
            "year_to": 2010,
            "sort": "release_date",
            "limit": 100,
        },
    )
    assert _slugs(year_window) == [
        "star-movie-702",
        "breaking-bad-tv-1399",
        "amelie-movie-701",
    ]
    exact_year = _get_ok(
        api_client,
        "/api/v1/movies",
        {"locale": "en", "year_from": 2001, "year_to": 2001, "limit": 100},
    )
    assert _slugs(exact_year) == ["amelie-movie-701"]
    undated_excluded = _get_ok(
        api_client,
        "/api/v1/titles",
        {"locale": "en", "year_from": 2000, "year_to": 2018, "limit": 100},
    )
    assert "the-undated-movie-705" not in _slugs(undated_excluded)

    min_rating = _get_ok(
        api_client,
        "/api/v1/titles",
        {
            "locale": "en",
            "min_rating": 8.0,
            "sort": "rating",
            "limit": 100,
        },
    )
    assert _slugs(min_rating) == [
        "breaking-bad-tv-1399",
        "fight-club-movie-550",
        "amelie-movie-701",
        "artificial-intelligence-movie-704",
    ]
    french = _get_ok(
        api_client,
        "/api/v1/movies",
        {"locale": "en", "language": "FR", "limit": 100},
    )
    assert _slugs(french) == ["amelie-movie-701"]
    english_tv = _get_ok(
        api_client,
        "/api/v1/tv-shows",
        {"locale": "en", "language": "en", "limit": 100},
    )
    assert _slugs(english_tv) == ["breaking-bad-tv-1399"]

    combined = _get_ok(
        api_client,
        "/api/v1/movies",
        {
            "locale": "en",
            "genre": "drama",
            "year_from": 2000,
            "year_to": 2015,
            "language": "en",
            "sort": "rating",
            "limit": 100,
        },
    )
    assert _slugs(combined) == [
        "star-movie-702",
        "distant-movie-703",
    ]

    bad_range = api_client.get(
        "/api/v1/titles",
        params={"year_from": 2020, "year_to": 2010},
    )
    error_body = _assert_error(
        bad_range,
        status_code=422,
        code="validation_error",
        message="Request validation failed.",
    )
    assert error_body["error"]["details"][0]["location"] == "query.year_from"

    invalid_queries: list[tuple[str, dict[str, Any]]] = [
        ("/api/v1/titles", {"year_from": 1800}),
        ("/api/v1/titles", {"year_to": 2101}),
        ("/api/v1/titles", {"min_rating": 10.1}),
        ("/api/v1/titles", {"min_rating": -0.1}),
        ("/api/v1/titles", {"sort": "title"}),
        ("/api/v1/titles", {"language": "e"}),
        ("/api/v1/titles", {"language": "en-US"}),
        ("/api/v1/titles", {"genre": ""}),
        ("/api/v1/titles", {"limit": 0}),
        ("/api/v1/titles", {"limit": 101}),
        ("/api/v1/titles", {"locale": "de"}),
        ("/api/v1/titles", {"kind": "book"}),
        ("/api/v1/search", {"q": "star", "sort": "best"}),
        ("/api/v1/search", {"q": "star", "year_from": 2020, "year_to": 2010}),
    ]
    for path, params in invalid_queries:
        response = api_client.get(path, params=params)
        _assert_error(
            response,
            status_code=422,
            code="validation_error",
        )


def test_cursor_fingerprint_binds_request_context(
    auth_settings: Settings,
    api_client: TestClient,
) -> None:
    _seed(auth_settings)

    title_page = _get_ok(
        api_client,
        "/api/v1/titles",
        {"locale": "en", "limit": 2, "sort": "popularity"},
    )
    title_cursor = title_page["next_cursor"]
    assert title_cursor

    for overrides in (
        {"sort": "rating"},
        {"sort": "release_date"},
        {"kind": "movie"},
        {"genre": "drama"},
        {"year_from": 2000},
        {"year_to": 2015},
        {"min_rating": 7.0},
        {"language": "en"},
    ):
        response = api_client.get(
            "/api/v1/titles",
            params={
                "locale": "en",
                "limit": 2,
                "sort": "popularity",
                "cursor": title_cursor,
                **overrides,
            },
        )
        _assert_error(response, status_code=400, code="invalid_cursor")

    _assert_error(
        api_client.get(
            "/api/v1/movies",
            params={
                "locale": "en",
                "limit": 2,
                "sort": "popularity",
                "cursor": title_cursor,
            },
        ),
        status_code=400,
        code="invalid_cursor",
    )

    movie_page = _get_ok(
        api_client,
        "/api/v1/movies",
        {"locale": "en", "limit": 2, "sort": "popularity"},
    )
    accepted = _get_ok(
        api_client,
        "/api/v1/movies",
        {
            "locale": "en",
            "limit": 2,
            "sort": "popularity",
            "cursor": movie_page["next_cursor"],
        },
    )
    assert _slugs(accepted) == [
        "artificial-intelligence-movie-704",
        "star-movie-702",
    ]

    search_page = _get_ok(
        api_client,
        "/api/v1/search",
        {"q": "star", "locale": "en", "limit": 2},
    )
    search_cursor = search_page["next_cursor"]
    assert search_cursor
    for overrides in (
        {"q": "fight"},
        {"locale": "fa"},
        {"sort": "popularity"},
        {"kind": "movie"},
        {"genre": "drama"},
        {"year_from": 2010},
        {"year_to": 2018},
        {"min_rating": 7.5},
        {"language": "en"},
    ):
        response = api_client.get(
            "/api/v1/search",
            params={
                "q": "star",
                "locale": "en",
                "limit": 2,
                "cursor": search_cursor,
                **overrides,
            },
        )
        _assert_error(response, status_code=400, code="invalid_cursor")

    handcrafted = encode_cursor(
        {"p": "10.000", "id": str(uuid.uuid4())},
    )
    _assert_error(
        api_client.get(
            "/api/v1/titles",
            params={"locale": "en", "cursor": handcrafted},
        ),
        status_code=400,
        code="invalid_cursor",
    )
    _assert_error(
        api_client.get(
            "/api/v1/search",
            params={"q": "star", "locale": "en", "cursor": "not-a-cursor"},
        ),
        status_code=400,
        code="invalid_cursor",
    )


def test_cursor_pagination_is_stable_under_inserts(
    auth_settings: Settings,
    api_client: TestClient,
) -> None:
    _seed(auth_settings)

    first_page = _get_ok(
        api_client,
        "/api/v1/titles",
        {"locale": "en", "limit": 2, "sort": "popularity"},
    )
    assert _slugs(first_page) == [
        "breaking-bad-tv-1399",
        "fight-club-movie-550",
    ]
    list_cursor = first_page["next_cursor"]
    assert list_cursor

    execute_sql(
        auth_settings.database_url,
        "INSERT INTO titles (id, kind, slug, original_title, original_language, "
        "status, popularity, vote_average, vote_count) "
        "VALUES (CAST(:id AS uuid), 'movie', 'cursor-interloper', "
        "'Cursor Interloper', 'en', 'released', 9999.000, 9.9, 50000)",
        {"id": str(uuid.uuid4())},
    )

    collected_slugs = list(_slugs(first_page))
    current: dict[str, Any] | None = {
        "locale": "en",
        "limit": 2,
        "sort": "popularity",
        "cursor": list_cursor,
    }
    next_cursor: str | None = None
    while current is not None:
        page = _get_ok(api_client, "/api/v1/titles", current)
        collected_slugs.extend(_slugs(page))
        next_cursor = page["next_cursor"]
        current = (
            {
                "locale": "en",
                "limit": 2,
                "sort": "popularity",
                "cursor": next_cursor,
            }
            if next_cursor is not None
            else None
        )
    assert "cursor-interloper" not in collected_slugs
    assert collected_slugs == ALL_TITLE_SLUGS_BY_POPULARITY
    assert len(collected_slugs) == len(set(collected_slugs))
    assert next_cursor is None

    search_first = _get_ok(
        api_client,
        "/api/v1/search",
        {"q": "star", "locale": "fa", "limit": 1},
    )
    assert _slugs(search_first) == ["star-movie-702"]
    search_cursor = search_first["next_cursor"]
    assert search_cursor

    imported_id = str(uuid.uuid4())
    execute_sql(
        auth_settings.database_url,
        "INSERT INTO titles (id, kind, slug, original_title, original_language, "
        "status, popularity, vote_average, vote_count) "
        "VALUES (CAST(:id AS uuid), 'movie', 'star-imported', 'Star Imported', "
        "'en', 'released', 1.000, 6.0, 10)",
        {"id": imported_id},
    )
    execute_sql(
        auth_settings.database_url,
        "INSERT INTO title_translations (title_id, locale, title, overview) "
        "VALUES (CAST(:id AS uuid), 'fa', 'Star', 'عنوان تازه')",
        {"id": imported_id},
    )

    search_slugs = _slugs(search_first)
    search_params: dict[str, Any] | None = {
        "q": "star",
        "locale": "fa",
        "limit": 1,
        "cursor": search_cursor,
    }
    while search_params is not None:
        page = _get_ok(api_client, "/api/v1/search", search_params)
        search_slugs.extend(_slugs(page))
        page_cursor = page["next_cursor"]
        search_params = (
            {
                "q": "star",
                "locale": "fa",
                "limit": 1,
                "cursor": page_cursor,
            }
            if page_cursor is not None
            else None
        )
    assert "star-imported" not in search_slugs
    assert search_slugs == [
        "star-movie-702",
        "star-child-movie-707",
        "distant-movie-703",
    ]


def test_deleted_and_merged_titles_and_people_are_excluded(
    auth_settings: Settings,
    api_client: TestClient,
) -> None:
    _seed(auth_settings)

    execute_sql(
        auth_settings.database_url,
        "UPDATE titles SET deleted_at = now() WHERE slug = 'distant-movie-703'",
    )
    deleted_search = _get_ok(
        api_client,
        "/api/v1/search",
        {"q": "distant", "locale": "en"},
    )
    assert deleted_search["items"] == []
    deleted_listing = _get_ok(
        api_client,
        "/api/v1/titles",
        {
            "locale": "en",
            "year_from": 2012,
            "year_to": 2012,
            "limit": 100,
        },
    )
    assert deleted_listing["items"] == []

    fight_club = next(
        item
        for item in _get_ok(
            api_client,
            "/api/v1/titles",
            {"locale": "en", "limit": 100},
        )["items"]
        if item["slug"] == "fight-club-movie-550"
    )
    alias_id = str(uuid.uuid4())
    execute_sql(
        auth_settings.database_url,
        "INSERT INTO titles (id, kind, slug, original_title, original_language, "
        "merged_into_title_id) "
        "VALUES (CAST(:id AS uuid), 'movie', 'alias-movie', 'Alias Mystery', 'en', "
        "CAST(:target AS uuid))",
        {"id": alias_id, "target": fight_club["id"]},
    )
    alias_search = _get_ok(
        api_client,
        "/api/v1/search",
        {"q": "alias mystery", "locale": "en"},
    )
    assert alias_search["items"] == []
    after_alias = _get_ok(
        api_client,
        "/api/v1/titles",
        {"locale": "en", "limit": 100},
    )
    assert "alias-movie" not in _slugs(after_alias)
    assert "distant-movie-703" not in _slugs(after_alias)

    norton = next(
        item
        for item in _get_ok(
            api_client,
            "/api/v1/people",
            {"locale": "en", "limit": 100},
        )["items"]
        if item["slug"] == "tmdb-person-1"
    )
    merged_person_id = str(uuid.uuid4())
    execute_sql(
        auth_settings.database_url,
        "INSERT INTO people (id, slug, original_name, merged_into_person_id) "
        "VALUES (CAST(:id AS uuid), 'alias-norton', 'Alias Norton', "
        "CAST(:target AS uuid))",
        {"id": merged_person_id, "target": norton["id"]},
    )
    execute_sql(
        auth_settings.database_url,
        "INSERT INTO person_translations (person_id, locale, name, biography) "
        "VALUES (CAST(:id AS uuid), 'fa', 'علی نورتون', NULL)",
        {"id": merged_person_id},
    )
    alias_people = _get_ok(
        api_client,
        "/api/v1/search/people",
        {"q": "Alias", "locale": "en"},
    )
    assert alias_people["items"] == []
    alias_translation = _get_ok(
        api_client,
        "/api/v1/search/people",
        {"q": "علی", "locale": "fa"},
    )
    assert alias_translation["items"] == []
    norton_search = _get_ok(
        api_client,
        "/api/v1/search/people",
        {"q": "norton", "locale": "en"},
    )
    assert _people_slugs(norton_search) == ["tmdb-person-1"]


def _people_slugs(body: dict[str, Any]) -> list[str]:
    return [item["slug"] for item in body["items"]]


def test_people_search_localization_normalization_and_cursor_binding(
    auth_settings: Settings,
    api_client: TestClient,
) -> None:
    _seed(auth_settings)

    original_search = _get_ok(
        api_client,
        "/api/v1/search/people",
        {"q": "norton", "locale": "en"},
    )
    assert _people_slugs(original_search) == ["tmdb-person-1"]
    assert original_search["items"][0]["name"] == "Edward Norton"
    assert original_search["items"][0]["localized_locale"] == "und"

    execute_sql(
        auth_settings.database_url,
        "INSERT INTO person_translations (person_id, locale, name, biography) "
        "SELECT id, 'fa', 'إدوارد نورتون', 'بیوگرافی فارسی' FROM people "
        "WHERE slug = 'tmdb-person-1'",
    )
    execute_sql(
        auth_settings.database_url,
        "INSERT INTO person_translations (person_id, locale, name, biography) "
        "SELECT id, 'fa', 'برد پیت نورتون', NULL FROM people "
        "WHERE slug = 'tmdb-person-2'",
    )

    persian = _get_ok(
        api_client,
        "/api/v1/search/people",
        {"q": "ادوارد", "locale": "fa"},
    )
    assert _people_slugs(persian) == ["tmdb-person-1"]
    assert persian["items"][0]["name"] == "إدوارد نورتون"
    assert persian["items"][0]["localized_locale"] == "fa"

    with_diacritics = _get_ok(
        api_client,
        "/api/v1/search/people",
        {"q": "إدوارد", "locale": "fa"},
    )
    assert _people_slugs(with_diacritics) == ["tmdb-person-1"]

    paged_people, cursors = _collect(
        api_client,
        "/api/v1/search/people",
        {"q": "نورتون", "locale": "fa"},
        page_size=1,
    )
    assert sorted(item["slug"] for item in paged_people) == [
        "tmdb-person-1",
        "tmdb-person-2",
    ]
    assert len(paged_people) == 2
    assert len(cursors) == 1
    assert all(item["localized_locale"] == "fa" for item in paged_people)

    fallback = _get_ok(
        api_client,
        "/api/v1/search/people",
        {"q": "cranston", "locale": "fa"},
    )
    assert _people_slugs(fallback) == ["tmdb-person-3"]
    assert fallback["items"][0]["name"] == "Bryan Cranston"
    assert fallback["items"][0]["localized_locale"] == "und"

    for query in ("zzzznonexistent", "   ", "!!!", "' OR 1=1; --"):
        empty = _get_ok(
            api_client,
            "/api/v1/search/people",
            {"q": query, "locale": "en"},
        )
        assert empty["items"] == [], query
        assert empty["next_cursor"] is None

    page = _get_ok(
        api_client,
        "/api/v1/search/people",
        {"q": "نورتون", "locale": "fa", "limit": 1},
    )
    cursor = page["next_cursor"]
    assert cursor
    _assert_error(
        api_client.get(
            "/api/v1/search/people",
            params={
                "q": "پیت",
                "locale": "fa",
                "limit": 1,
                "cursor": cursor,
            },
        ),
        status_code=400,
        code="invalid_cursor",
    )
    _assert_error(
        api_client.get(
            "/api/v1/search/people",
            params={
                "q": "نورتون",
                "locale": "en",
                "limit": 1,
                "cursor": cursor,
            },
        ),
        status_code=400,
        code="invalid_cursor",
    )
    accepted = _get_ok(
        api_client,
        "/api/v1/search/people",
        {
            "q": "  نورتون  ",
            "locale": "fa",
            "limit": 1,
            "cursor": cursor,
        },
    )
    assert len(accepted["items"]) == 1

    _assert_error(
        api_client.get("/api/v1/search/people"),
        status_code=422,
        code="validation_error",
    )


def test_search_endpoints_are_public_and_read_only(
    auth_settings: Settings,
    api_client: TestClient,
) -> None:
    _seed(auth_settings)

    for path, params in (
        ("/api/v1/search", {"q": "star", "locale": "en"}),
        ("/api/v1/search/people", {"q": "norton", "locale": "en"}),
        ("/api/v1/titles", {"locale": "en", "sort": "rating"}),
        ("/api/v1/movies", {"locale": "en", "genre": "drama"}),
        ("/api/v1/tv-shows", {"locale": "en", "min_rating": 8}),
    ):
        body = _get_ok(api_client, path, params)
        assert body["items"], path

    for path in ("/api/v1/search", "/api/v1/search/people", "/api/v1/titles"):
        response = api_client.post(path, json={"q": "star"})
        assert response.status_code == 405, response.text
        assert response.headers["cache-control"] == "no-store"
        assert response.json()["error"]["code"] == "method_not_allowed"
    listed = _get_ok(
        api_client,
        "/api/v1/titles",
        {"locale": "en", "limit": 100},
    )
    assert len(listed["items"]) == len(ALL_TITLE_SLUGS_BY_POPULARITY)


def test_search_and_filter_query_budget_at_seed_scale(
    auth_settings: Settings,
    api_client: TestClient,
) -> None:
    _seed(auth_settings)
    execute_sql(
        auth_settings.database_url,
        "INSERT INTO titles (id, kind, slug, original_title, original_language, "
        "status, first_release_date, popularity, vote_average, vote_count) "
        "SELECT gen_random_uuid(), 'movie', 'perf-movie-' || n, "
        "'Performance Feature ' || n, 'en', 'released', "
        "DATE '2000-01-01' + (n % 3650), "
        "(n % 500)::numeric(10, 3), "
        "(5.0 + (n % 50) / 10.0)::numeric(3, 1), "
        "n * 10 "
        "FROM generate_series(1, 400) AS n",
    )
    execute_sql(
        auth_settings.database_url,
        "INSERT INTO title_translations (title_id, locale, title, overview) "
        "SELECT id, 'en', 'Performance Feature ' || "
        "substring(slug from 'perf-movie-([0-9]+)'), "
        "'A measured performance story about feature ' || "
        "substring(slug from 'perf-movie-([0-9]+)') "
        "FROM titles WHERE slug LIKE 'perf-movie-%'",
    )
    total = _get_ok(
        api_client,
        "/api/v1/titles",
        {"locale": "en", "limit": 1},
    )
    assert total["items"]
    count_rows = fetch_all(
        auth_settings.database_url,
        "SELECT count(*) AS total FROM titles WHERE deleted_at IS NULL",
    )
    assert count_rows[0]["total"] == 408

    requests: list[tuple[str, dict[str, Any]]] = [
        (
            "/api/v1/search",
            {"q": "performance", "locale": "en", "limit": 20},
        ),
        (
            "/api/v1/search",
            {
                "q": "performance story",
                "locale": "en",
                "min_rating": 7,
                "sort": "rating",
                "limit": 20,
            },
        ),
        (
            "/api/v1/search",
            {
                "q": "performance",
                "locale": "en",
                "year_from": 2001,
                "year_to": 2008,
                "sort": "release_date",
                "limit": 20,
            },
        ),
        (
            "/api/v1/titles",
            {
                "locale": "en",
                "sort": "rating",
                "min_rating": 8,
                "language": "en",
                "limit": 20,
            },
        ),
        (
            "/api/v1/titles",
            {
                "locale": "en",
                "sort": "release_date",
                "year_from": 2001,
                "year_to": 2008,
                "limit": 20,
            },
        ),
        (
            "/api/v1/search/people",
            {"q": "norton", "locale": "en", "limit": 20},
        ),
    ]

    for path, params in requests:
        warm = api_client.get(path, params=params)
        assert warm.status_code == 200, warm.text
        assert warm.headers["cache-control"] == CACHE_CONTROL
        assert warm.json()["items"], (path, params)

    latencies: list[float] = []
    for _ in range(10):
        for path, params in requests:
            started = time.perf_counter()
            response = api_client.get(path, params=params)
            latencies.append(time.perf_counter() - started)
            assert response.status_code == 200, response.text
            assert response.json()["items"], (path, params)

    latencies.sort()
    p95_index = max(0, math.ceil(0.95 * len(latencies)) - 1)
    p95_seconds = latencies[p95_index]
    assert p95_seconds < 1.0, (
        f"p95 search/filter latency {p95_seconds:.3f}s exceeded 1.0s budget "
        f"over {len(latencies)} requests"
    )
