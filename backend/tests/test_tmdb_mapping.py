from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pytest

from app.integrations.provider import ProviderPayloadError
from app.integrations.tmdb.mapping import (
    image_url,
    map_movie_status,
    map_tv_status,
    parse_list_payload,
    parse_season_payload,
    parse_title_payload,
    parse_watch_providers_payload,
)

IMAGE_BASE = "https://image.tmdb.org/t/p"


def _movie_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "id": 550,
        "title": "Fight Club",
        "original_title": "Fight Club",
        "original_language": "EN",
        "status": "Released",
        "release_date": "1999-10-15",
        "popularity": 100.5,
        "vote_average": 8.4,
        "vote_count": 30000,
        "poster_path": "/fc.jpg",
        "backdrop_path": "/fc-bg.jpg",
        "runtime": 139,
        "budget": 63000000,
        "revenue": 0,
        "translations": {
            "translations": [
                {
                    "iso_639_1": "en",
                    "iso_3166_1": "US",
                    "data": {
                        "title": "Fight Club",
                        "overview": "EN overview",
                        "tagline": "EN tagline",
                    },
                },
                {
                    "iso_639_1": "en",
                    "iso_3166_1": "GB",
                    "data": {
                        "title": "Fight Club UK",
                        "overview": "UK overview",
                        "tagline": "UK tagline",
                    },
                },
                {
                    "iso_639_1": "fa",
                    "iso_3166_1": "IR",
                    "data": {
                        "title": "باشگاه مشت‌زنی",
                        "overview": "FA overview",
                        "tagline": "FA tagline",
                    },
                },
                {
                    "iso_639_1": "fa",
                    "iso_3166_1": "AF",
                    "data": {
                        "title": "FA Afghanistan",
                        "overview": None,
                        "tagline": None,
                    },
                },
                {
                    "iso_639_1": "de",
                    "iso_3166_1": "DE",
                    "data": {
                        "title": "Kampfclub",
                        "overview": "DE overview",
                        "tagline": "DE tagline",
                    },
                },
                {
                    "iso_639_1": "en",
                    "iso_3166_1": "ZZ",
                    "data": {"title": "", "overview": "", "tagline": ""},
                },
            ]
        },
        "genres": [
            {"id": 18, "name": "Drama"},
            {"id": 18, "name": "Duplicate Drama"},
            {"id": "53", "name": "Thriller"},
            {"id": 80},
        ],
        "credits": {
            "cast": [
                {
                    "id": 1,
                    "name": "Edward Norton",
                    "character": "The Narrator",
                    "order": 0,
                    "known_for_department": "Acting",
                    "popularity": 20,
                    "profile_path": "/norton.jpg",
                },
                {
                    "id": 1,
                    "name": "Edward Norton",
                    "character": "The Narrator",
                    "order": 0,
                    "known_for_department": "Acting",
                    "popularity": 20,
                    "profile_path": "/norton.jpg",
                },
                {
                    "id": 2,
                    "name": "Brad Pitt",
                    "character": "Tyler Durden",
                    "order": 1,
                    "known_for_department": "Acting",
                    "popularity": 30,
                    "profile_path": None,
                },
                {
                    "id": 3,
                    "name": "Unordered Actor",
                    "character": "Minor",
                    "order": None,
                    "known_for_department": "Acting",
                    "popularity": -5,
                    "profile_path": "//bad",
                },
            ],
            "crew": [
                {
                    "id": 4,
                    "name": "David Fincher",
                    "job": "Director",
                    "department": "Directing",
                    "known_for_department": "Directing",
                    "popularity": 10,
                    "profile_path": None,
                },
                {
                    "id": 4,
                    "name": "David Fincher",
                    "job": "Director",
                    "department": "Directing",
                    "known_for_department": "Directing",
                    "popularity": 10,
                    "profile_path": None,
                },
                {
                    "id": 5,
                    "name": "Some Grip",
                    "job": "Grip",
                    "department": "Camera",
                    "popularity": 1,
                    "profile_path": None,
                },
                {
                    "id": 6,
                    "name": "Jim Uhls",
                    "job": "Screenplay",
                    "department": "Writing",
                    "popularity": 2,
                    "profile_path": None,
                },
            ],
        },
        "videos": {
            "results": [
                {
                    "site": "YouTube",
                    "official": True,
                    "key": "fcTRAILER01",
                    "type": "Trailer",
                    "name": "Trailer",
                    "iso_639_1": "en",
                    "published_at": "2015-01-01T00:00:00.000Z",
                },
                {
                    "site": "YouTube",
                    "official": False,
                    "key": "unofficial1",
                    "type": "Clip",
                    "name": "Unofficial",
                    "iso_639_1": "en",
                },
                {
                    "site": "Vimeo",
                    "official": True,
                    "key": "vimeo12345",
                    "type": "Trailer",
                    "name": "Vimeo",
                },
                {
                    "site": "YouTube",
                    "official": True,
                    "key": "bad key!",
                    "type": "Trailer",
                    "name": "Bad key",
                },
                {
                    "site": "YouTube",
                    "official": True,
                    "key": "short",
                    "type": "Trailer",
                    "name": "Short key",
                },
                {
                    "site": "YouTube",
                    "official": True,
                    "key": "fcTRAILER01",
                    "type": "Teaser",
                    "name": "Duplicate key",
                },
                {
                    "site": "YouTube",
                    "official": True,
                    "key": "clipKEY01",
                    "type": "UnknownType",
                    "name": "Clip",
                    "iso_639_1": "xx-YY",
                },
            ]
        },
        "external_ids": {"imdb_id": "tt0137523"},
    }
    payload.update(overrides)
    return payload


def _tv_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "id": 1399,
        "name": "Breaking Bad",
        "original_name": "Breaking Bad",
        "original_language": "en",
        "status": "Ended",
        "first_air_date": "2008-01-20",
        "last_air_date": "2013-09-29",
        "popularity": 200,
        "vote_average": 8.9,
        "vote_count": 12000,
        "poster_path": "/bb.jpg",
        "backdrop_path": "/bb-bg.jpg",
        "in_production": False,
        "number_of_seasons": 5,
        "number_of_episodes": 62,
        "runtime": 45,
        "created_by": [
            {"id": 7, "name": "Vince Gilligan", "profile_path": "/vg.jpg"},
        ],
        "credits": {
            "cast": [
                {
                    "id": 3,
                    "name": "Bryan Cranston",
                    "character": "Walter White",
                    "order": 0,
                    "known_for_department": "Acting",
                    "popularity": 25,
                    "profile_path": "/cranston.jpg",
                }
            ],
            "crew": [
                {
                    "id": 7,
                    "name": "Vince Gilligan",
                    "job": "Executive Producer",
                    "department": "Production",
                    "popularity": 5,
                    "profile_path": "/vg.jpg",
                }
            ],
        },
        "videos": {"results": []},
        "external_ids": {"imdb_id": "tt0903747"},
        "seasons": [
            {
                "season_number": 1,
                "name": "Season 1",
                "overview": "First season",
                "air_date": "2008-01-20",
                "episode_count": 7,
                "poster_path": "/s1.jpg",
            },
            {
                "season_number": 1,
                "name": "Duplicate Season 1",
                "episode_count": 7,
            },
            {
                "season_number": 0,
                "name": "Specials",
                "episode_count": 3,
            },
            {
                "season_number": 2,
                "name": "",
                "overview": None,
                "air_date": "2009-03-08",
                "episode_count": 13,
                "poster_path": None,
            },
            {"season_number": None, "name": "Invalid"},
        ],
    }
    payload.update(overrides)
    return payload


def _season_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "season_number": 1,
        "name": "Season 1",
        "overview": "EN season overview",
        "air_date": "2008-01-20",
        "poster_path": "/s1.jpg",
        "translations": {
            "translations": [
                {
                    "iso_639_1": "en",
                    "iso_3166_1": "US",
                    "data": {"name": "Season One", "overview": "EN translation"},
                }
            ]
        },
        "episodes": [
            {
                "episode_number": 1,
                "name": "Pilot",
                "overview": "EN pilot overview",
                "air_date": "2008-01-20",
                "runtime": 58,
                "still_path": "/pilot.jpg",
            },
            {
                "episode_number": 1,
                "name": "Duplicate Pilot",
                "overview": "Duplicate",
            },
            {
                "episode_number": 2,
                "name": "",
                "overview": None,
                "air_date": None,
                "runtime": 0,
                "still_path": None,
            },
            {"episode_number": 0, "name": "Zero"},
            {"episode_number": None, "name": "Missing number"},
        ],
    }
    payload.update(overrides)
    return payload


def _fa_season_payload() -> dict[str, Any]:
    return {
        "season_number": 1,
        "name": "فصل اول",
        "overview": "خلاصه فصل",
        "episodes": [
            {
                "episode_number": 1,
                "name": "قسمت آزمایشی",
                "overview": "خلاصه قسمت",
            },
            {
                "episode_number": 2,
                "name": "",
                "overview": "فقط خلاصه",
            },
        ],
    }


def test_parse_movie_payload_normalizes_fields_and_filters_children() -> None:
    parsed = parse_title_payload(
        _movie_payload(),
        media_type="movie",
        image_base_url=f"{IMAGE_BASE}/",
    )

    assert parsed.media_type == "movie"
    assert parsed.external_id == "550"
    assert parsed.original_title == "Fight Club"
    assert parsed.original_language == "en"
    assert parsed.status == "released"
    assert parsed.first_release_date == date(1999, 10, 15)
    assert parsed.popularity == Decimal("100.500")
    assert parsed.vote_average == Decimal("8.4")
    assert parsed.vote_count == 30000
    assert parsed.poster_url == f"{IMAGE_BASE}/w500/fc.jpg"
    assert parsed.backdrop_url == f"{IMAGE_BASE}/w780/fc-bg.jpg"
    assert parsed.runtime_minutes == 139
    assert parsed.budget == 63000000
    assert parsed.revenue is None
    assert parsed.imdb_id == "tt0137523"
    assert parsed.last_air_date is None
    assert parsed.number_of_seasons is None
    assert parsed.number_of_episodes is None
    assert parsed.in_production is False
    assert parsed.seasons == ()

    translations = {item.locale: item for item in parsed.translations}
    assert set(translations) == {"en", "fa"}
    assert translations["en"].title == "Fight Club"
    assert translations["en"].overview == "EN overview"
    assert translations["en"].tagline == "EN tagline"
    assert translations["fa"].title == "باشگاه مشت‌زنی"
    assert translations["fa"].overview == "FA overview"
    assert translations["fa"].tagline == "FA tagline"

    assert [(genre.external_id, genre.name) for genre in parsed.genres] == [
        ("18", "Drama"),
        ("53", "Thriller"),
        ("80", "Genre 80"),
    ]

    cast = [credit for credit in parsed.credits if credit.credit_type == "cast"]
    crew = [credit for credit in parsed.credits if credit.credit_type == "crew"]
    assert [credit.name for credit in cast] == [
        "Edward Norton",
        "Brad Pitt",
        "Unordered Actor",
    ]
    assert cast[0].person_external_id == "1"
    assert cast[0].character_name == "The Narrator"
    assert cast[0].billing_order == 0
    assert cast[0].popularity == Decimal("20")
    assert cast[0].profile_url == f"{IMAGE_BASE}/w185/norton.jpg"
    assert cast[0].job is None
    assert cast[0].department is None
    assert cast[1].billing_order == 1
    assert cast[1].profile_url is None
    assert cast[2].billing_order == 2
    assert cast[2].popularity == Decimal("0")
    assert cast[2].profile_url is None

    assert [(credit.name, credit.job) for credit in crew] == [
        ("David Fincher", "Director"),
        ("Jim Uhls", "Screenplay"),
    ]
    assert crew[0].department == "Directing"
    assert crew[0].billing_order is None
    assert crew[0].character_name is None
    assert crew[0].profile_url is None

    assert [(video.external_video_id, video.video_type) for video in parsed.videos] == [
        ("fcTRAILER01", "trailer"),
        ("clipKEY01", "other"),
    ]
    trailer = parsed.videos[0]
    assert trailer.provider == "youtube"
    assert trailer.name == "Trailer"
    assert trailer.language == "en"
    assert trailer.is_official is True
    assert trailer.published_at == datetime(2015, 1, 1, tzinfo=UTC)
    assert trailer.thumbnail_url is None
    assert parsed.videos[1].language is None


def test_parse_tv_payload_includes_creators_seasons_and_subtype_fields() -> None:
    parsed = parse_title_payload(
        _tv_payload(),
        media_type="tv_show",
        image_base_url=IMAGE_BASE,
    )

    assert parsed.media_type == "tv_show"
    assert parsed.external_id == "1399"
    assert parsed.original_title == "Breaking Bad"
    assert parsed.status == "ended"
    assert parsed.first_release_date == date(2008, 1, 20)
    assert parsed.last_air_date == date(2013, 9, 29)
    assert parsed.number_of_seasons == 5
    assert parsed.number_of_episodes == 62
    assert parsed.in_production is False
    assert parsed.runtime_minutes is None
    assert parsed.budget is None
    assert parsed.revenue is None
    assert parsed.imdb_id == "tt0903747"

    crew = [credit for credit in parsed.credits if credit.credit_type == "crew"]
    assert [(credit.name, credit.job, credit.department) for credit in crew] == [
        ("Vince Gilligan", "Executive Producer", "Production"),
        ("Vince Gilligan", "Creator", "Production"),
    ]
    creator = crew[1]
    assert creator.person_external_id == "7"
    assert creator.known_for_department == "Production"
    assert creator.popularity == Decimal("0")
    assert creator.profile_url == f"{IMAGE_BASE}/w185/vg.jpg"
    assert creator.billing_order is None

    assert [season.season_number for season in parsed.seasons] == [1, 0, 2]
    first = parsed.seasons[0]
    assert first.name == "Season 1"
    assert first.overview == "First season"
    assert first.air_date == date(2008, 1, 20)
    assert first.episode_count == 7
    assert first.poster_url == f"{IMAGE_BASE}/w500/s1.jpg"
    assert parsed.seasons[1].name == "Specials"
    assert parsed.seasons[2].name == "Season 2"
    assert parsed.seasons[2].air_date == date(2009, 3, 8)
    assert parsed.seasons[2].poster_url is None


def test_missing_optional_blocks_use_defaults() -> None:
    payload = _movie_payload(
        genres=None,
        external_ids=None,
        runtime=0,
        budget=0,
        revenue="not-a-number",
        vote_average=15,
        popularity=-3,
        vote_count="bad",
        status="Unknown status",
        original_language="",
    )
    for key in ("translations", "credits", "videos"):
        payload.pop(key)
    parsed = parse_title_payload(payload, media_type="movie", image_base_url=IMAGE_BASE)

    assert parsed.translations == ()
    assert parsed.genres == ()
    assert parsed.credits == ()
    assert parsed.videos == ()
    assert parsed.imdb_id is None
    assert parsed.runtime_minutes is None
    assert parsed.budget is None
    assert parsed.revenue is None
    assert parsed.vote_average == Decimal("10.0")
    assert parsed.popularity == Decimal("0.000")
    assert parsed.vote_count == 0
    assert parsed.status == "announced"
    assert parsed.original_language == "und"


def test_movie_revenue_is_kept_when_positive() -> None:
    parsed = parse_title_payload(
        _movie_payload(revenue=101200000, budget=0),
        media_type="movie",
        image_base_url=IMAGE_BASE,
    )

    assert parsed.budget is None
    assert parsed.revenue == 101200000


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("rumored", "announced"),
        ("planned", "announced"),
        ("In Production", "in_production"),
        ("post production", "post_production"),
        ("Released", "released"),
        ("canceled", "canceled"),
        ("cancelled", "canceled"),
        ("something else", "announced"),
        (None, "announced"),
        (123, "announced"),
    ],
)
def test_movie_status_mapping(status: object, expected: str) -> None:
    assert map_movie_status(status) == expected


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("Returning Series", "returning_series"),
        ("Planned", "announced"),
        ("Pilot", "in_production"),
        ("Ended", "ended"),
        ("Cancelled", "canceled"),
        ("unknown", "announced"),
        (None, "announced"),
    ],
)
def test_tv_status_mapping(status: object, expected: str) -> None:
    assert map_tv_status(status) == expected


@pytest.mark.parametrize(
    "payload",
    [
        _movie_payload(id=550, title="", original_title=""),
        _movie_payload(id=True),
        _movie_payload(id="abc"),
        _movie_payload(id=""),
        _movie_payload(popularity="NaN"),
        _movie_payload(popularity="not-a-number"),
        _movie_payload(popularity=True),
        _movie_payload(genres="not-a-list"),
        _movie_payload(credits=[]),
        _movie_payload(videos={"results": "not-a-list"}),
        _movie_payload(translations={"translations": "not-a-list"}),
    ],
)
def test_invalid_movie_payloads_raise_provider_payload_error(
    payload: dict[str, Any],
) -> None:
    with pytest.raises(ProviderPayloadError):
        parse_title_payload(payload, media_type="movie", image_base_url=IMAGE_BASE)


def test_tv_payload_requires_title_and_step_creator_name() -> None:
    with pytest.raises(ProviderPayloadError, match="title"):
        parse_title_payload(
            _tv_payload(name="", original_name=""),
            media_type="tv_show",
            image_base_url=IMAGE_BASE,
        )
    with pytest.raises(ProviderPayloadError, match="creator"):
        parse_title_payload(
            _tv_payload(created_by=[{"id": 7, "name": ""}]),
            media_type="tv_show",
            image_base_url=IMAGE_BASE,
        )
    with pytest.raises(ProviderPayloadError, match="seasons"):
        parse_title_payload(
            _tv_payload(seasons="invalid"),
            media_type="tv_show",
            image_base_url=IMAGE_BASE,
        )


def test_parse_list_payload_validates_results() -> None:
    items, total_pages = parse_list_payload(
        {"results": [{"id": 550}, {"id": "42"}], "total_pages": 3},
        media_type="movie",
    )

    assert items == ("550", "42")
    assert total_pages == 3
    assert parse_list_payload({"results": []}, media_type="movie") == ((), 1)
    assert parse_list_payload(
        {"results": [], "total_pages": 0},
        media_type="movie",
    ) == ((), 1)
    for bad in (
        {"results": "not-a-list"},
        {"results": [{"id": "abc"}]},
        {"results": [{"id": True}]},
        {"results": ["not-an-object"]},
        {},
    ):
        with pytest.raises(ProviderPayloadError):
            parse_list_payload(bad, media_type="movie")


def test_parse_season_merges_english_translation_and_fa_payload() -> None:
    season = parse_season_payload(
        _season_payload(),
        image_base_url=IMAGE_BASE,
        fa_payload=_fa_season_payload(),
    )

    assert season.season_number == 1
    assert season.name == "Season 1"
    assert season.overview == "EN season overview"
    assert season.air_date == date(2008, 1, 20)
    assert season.episode_count == 2
    assert season.poster_url == f"{IMAGE_BASE}/w500/s1.jpg"

    translations = {item.locale: item for item in season.translations}
    assert set(translations) == {"en", "fa"}
    assert translations["en"].text == "Season One"
    assert translations["en"].overview == "EN translation"
    assert translations["fa"].text == "فصل اول"
    assert translations["fa"].overview == "خلاصه فصل"

    assert [episode.episode_number for episode in season.episodes] == [1, 2]
    pilot, second = season.episodes
    pilot_translations = {item.locale: item for item in pilot.translations}
    assert pilot_translations["en"].text == "Pilot"
    assert pilot_translations["en"].overview == "EN pilot overview"
    assert pilot_translations["fa"].text == "قسمت آزمایشی"
    assert pilot_translations["fa"].overview == "خلاصه قسمت"
    assert pilot.air_date == date(2008, 1, 20)
    assert pilot.runtime_minutes == 58
    assert pilot.still_url == f"{IMAGE_BASE}/w300/pilot.jpg"

    second_translations = {item.locale: item for item in second.translations}
    assert second_translations["en"].text == "Episode 2"
    assert second_translations["en"].overview is None
    assert second_translations["fa"].text == "Episode 2"
    assert second_translations["fa"].overview == "فقط خلاصه"
    assert second.air_date is None
    assert second.runtime_minutes is None
    assert second.still_url is None


def test_parse_season_without_fa_payload_or_translations_uses_fallbacks() -> None:
    payload = _season_payload(episodes=[], name="")
    payload.pop("translations")
    payload["episode_count"] = 0
    season = parse_season_payload(payload, image_base_url=IMAGE_BASE)

    assert season.name == "Season 1"
    assert season.overview == "EN season overview"
    assert season.episodes == ()
    assert season.episode_count == 0
    assert [(item.locale, item.text) for item in season.translations] == [("en", "Season 1")]

    explicit_payload = _season_payload(episodes=[], episode_count=8)
    explicit_payload.pop("translations")
    explicit_count = parse_season_payload(
        explicit_payload,
        image_base_url=IMAGE_BASE,
    )
    assert explicit_count.episode_count == 8

    no_translations = _season_payload()
    no_translations.pop("translations")
    season_without_fa = parse_season_payload(
        no_translations,
        image_base_url=IMAGE_BASE,
    )
    assert {item.locale for item in season_without_fa.translations} == {"en"}
    assert season_without_fa.episodes[0].still_url == f"{IMAGE_BASE}/w300/pilot.jpg"


def test_parse_season_does_not_duplicate_existing_fa_translation() -> None:
    payload = _season_payload()
    payload["translations"] = {
        "translations": [
            {
                "iso_639_1": "fa",
                "iso_3166_1": "IR",
                "data": {"name": "فصل یک", "overview": "از payload اصلی"},
            }
        ]
    }
    season = parse_season_payload(
        payload,
        image_base_url=IMAGE_BASE,
        fa_payload=_fa_season_payload(),
    )

    translations = {item.locale: item for item in season.translations}
    assert set(translations) == {"en", "fa"}
    assert translations["fa"].text == "فصل یک"
    assert translations["fa"].overview == "از payload اصلی"
    assert translations["en"].text == "Season 1"


@pytest.mark.parametrize(
    "payload",
    [
        _season_payload(season_number=None),
        _season_payload(season_number=-1),
        _season_payload(season_number=True),
        _season_payload(episodes="not-a-list"),
        _season_payload(translations={"translations": "not-a-list"}),
    ],
)
def test_invalid_season_payloads_raise_provider_payload_error(
    payload: dict[str, Any],
) -> None:
    with pytest.raises(ProviderPayloadError):
        parse_season_payload(payload, image_base_url=IMAGE_BASE)


@pytest.mark.parametrize(
    "path",
    [
        None,
        123,
        "",
        "no-leading-slash.jpg",
        "//evil.example/x.jpg",
        "/a//b.jpg",
        "/../secret.jpg",
        "/a b.jpg",
    ],
)
def test_image_url_rejects_invalid_paths(path: object) -> None:
    assert image_url(IMAGE_BASE, path, "w500") is None


def test_image_url_builds_sized_url() -> None:
    assert image_url(f"{IMAGE_BASE}/", "/poster.jpg", "w500") == f"{IMAGE_BASE}/w500/poster.jpg"


def _watch_providers_payload() -> dict[str, Any]:
    return {
        "id": 550,
        "results": {
            "US": {
                "link": "https://www.themoviedb.org/movie/550/watch?locale=US",
                "flatrate": [
                    {
                        "provider_id": 8,
                        "provider_name": "Netflix",
                        "logo_path": "/netflix.jpg",
                        "display_priority": 1,
                    },
                    {
                        "provider_id": 8,
                        "provider_name": "Netflix",
                        "logo_path": "/netflix.jpg",
                        "display_priority": 1,
                    },
                ],
                "rent": [
                    {
                        "provider_id": 2,
                        "provider_name": "Apple TV",
                        "logo_path": None,
                        "display_priority": 2,
                    }
                ],
                "free": [
                    {
                        "provider_id": 9,
                        "provider_name": "Fixture Free",
                        "logo_path": "/free.jpg",
                        "display_priority": 3,
                    }
                ],
                "ads": [
                    {
                        "provider_id": 10,
                        "provider_name": "Fixture Ads",
                        "logo_path": "/ads.jpg",
                        "display_priority": 4,
                    }
                ],
            },
            "IR": {
                "link": "https://www.themoviedb.org/movie/550/watch?locale=IR",
                "buy": [
                    {
                        "provider_id": 11,
                        "provider_name": "Fixture Buy",
                        "logo_path": None,
                        "display_priority": 5,
                    }
                ],
            },
            "DE": {
                # Regions without a TMDB link are skipped rather than stored
                # with a fabricated URL.
                "flatrate": [
                    {
                        "provider_id": 8,
                        "provider_name": "Netflix",
                        "logo_path": "/netflix.jpg",
                        "display_priority": 1,
                    }
                ]
            },
        },
    }


def test_parse_watch_providers_payload_builds_region_offers() -> None:
    availability = parse_watch_providers_payload(
        _watch_providers_payload(),
        media_type="movie",
        external_id="550",
        regions=("US", "IR", "GB"),
        image_base_url=IMAGE_BASE,
    )

    assert availability.media_type == "movie"
    assert availability.external_id == "550"
    offers = availability.offers
    assert [(o.region, o.offer_type, o.provider_name) for o in offers] == [
        ("US", "flatrate", "Netflix"),
        ("US", "rent", "Apple TV"),
        ("US", "free", "Fixture Free"),
        ("US", "ads", "Fixture Ads"),
        ("IR", "buy", "Fixture Buy"),
    ]
    netflix = offers[0]
    assert netflix.provider_external_id == "8"
    assert netflix.provider_logo_url == "https://image.tmdb.org/t/p/w92/netflix.jpg"
    assert netflix.quality == "unknown"
    assert netflix.deep_link_url == "https://www.themoviedb.org/movie/550/watch?locale=US"
    apple_tv = offers[1]
    assert apple_tv.provider_logo_url is None
    assert offers[4].deep_link_url == "https://www.themoviedb.org/movie/550/watch?locale=IR"


def test_parse_watch_providers_payload_validates_identity_and_skips_malformed() -> None:
    with pytest.raises(ProviderPayloadError, match="does not match"):
        parse_watch_providers_payload(
            _watch_providers_payload(),
            media_type="movie",
            external_id="551",
            regions=("US",),
            image_base_url=IMAGE_BASE,
        )

    payload = {
        "id": 550,
        "results": {
            "US": {
                "link": "https://www.themoviedb.org/movie/550/watch?locale=US",
                "flatrate": "not-a-list",
                "rent": [
                    {"provider_id": 2, "provider_name": "Fixture Rent", "logo_path": None},
                    {"provider_id": "bad", "provider_name": "Skipped"},
                    {"provider_id": 3, "provider_name": ""},
                ],
            }
        },
    }
    availability = parse_watch_providers_payload(
        payload,
        media_type="movie",
        external_id="550",
        regions=("US", "us", "gb"),
        image_base_url=IMAGE_BASE,
    )
    assert [o.provider_external_id for o in availability.offers] == ["2"]
