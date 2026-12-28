from __future__ import annotations

from typing import Any, cast

import pytest

from app.core.config import Settings
from app.integrations.provider import (
    ProviderNotConfiguredError,
    ProviderPayloadError,
    ProviderRequestError,
)
from app.integrations.tmdb.client import TmdbHttpClient
from app.integrations.tmdb.provider import (
    TmdbProvider,
    create_tmdb_provider,
)

IMAGE_BASE = "https://image.tmdb.org/t/p"


class FakeTmdbClient:
    def __init__(self, responses: dict[tuple[str, str | None], Any]) -> None:
        self._responses = responses
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def get_json(
        self,
        path: str,
        params: dict[str, str | int] | None = None,
    ) -> dict[str, Any]:
        call_params = dict(params or {})
        self.calls.append((path, call_params))
        language = call_params.get("language")
        response = self._responses[(path, cast(str | None, language))]
        if isinstance(response, BaseException):
            raise response
        return cast(dict[str, Any], response)


def _provider(
    responses: dict[tuple[str, str | None], Any] | None = None,
) -> tuple[TmdbProvider, FakeTmdbClient]:
    client = FakeTmdbClient(responses or {})
    provider = TmdbProvider(cast(TmdbHttpClient, client), image_base_url=IMAGE_BASE)
    return provider, client


def _movie_payload() -> dict[str, Any]:
    return {
        "id": 550,
        "title": "Fight Club",
        "original_title": "Fight Club",
        "original_language": "en",
    }


def _tv_payload() -> dict[str, Any]:
    return {
        "id": 1399,
        "name": "Breaking Bad",
        "original_name": "Breaking Bad",
        "original_language": "en",
        "created_by": [],
        "seasons": [],
    }


def test_unconfigured_provider_reports_clear_error_without_calls() -> None:
    provider = TmdbProvider(None, image_base_url=IMAGE_BASE)

    assert provider.is_configured() is False
    for action in (
        lambda: provider.fetch_list("movie", "popular", 1),
        lambda: provider.fetch_title("movie", "550"),
        lambda: provider.fetch_season("1399", 1),
    ):
        with pytest.raises(ProviderNotConfiguredError, match="TMDB_API_KEY"):
            action()


def test_from_settings_requires_nonblank_api_key(
    valid_settings_kwargs: dict[str, Any],
) -> None:
    without_key = create_tmdb_provider(Settings(**valid_settings_kwargs))
    assert without_key.is_configured() is False

    blank = create_tmdb_provider(Settings(**{**valid_settings_kwargs, "tmdb_api_key": "   "}))
    assert blank.is_configured() is False

    configured = create_tmdb_provider(
        Settings(**{**valid_settings_kwargs, "tmdb_api_key": "test-key"})
    )
    assert configured.is_configured() is True


def test_fetch_title_requests_expected_paths_and_append_parameters() -> None:
    provider, client = _provider(
        {
            ("/movie/550", "en-US"): _movie_payload(),
            ("/tv/1399", "en-US"): _tv_payload(),
        }
    )
    append = "translations,credits,videos,external_ids"

    movie = provider.fetch_title("movie", "550")
    tv_show = provider.fetch_title("tv_show", "1399")

    assert movie.media_type == "movie"
    assert movie.external_id == "550"
    assert movie.original_title == "Fight Club"
    assert tv_show.media_type == "tv_show"
    assert tv_show.external_id == "1399"
    assert tv_show.original_title == "Breaking Bad"
    assert client.calls == [
        (
            "/movie/550",
            {"language": "en-US", "append_to_response": append},
        ),
        (
            "/tv/1399",
            {"language": "en-US", "append_to_response": append},
        ),
    ]


@pytest.mark.parametrize(
    ("media_type", "external_id"),
    [
        ("person", "550"),
        ("movie", "abc"),
        ("movie", "../550"),
        ("movie", ""),
    ],
)
def test_fetch_title_rejects_invalid_inputs_without_requests(
    media_type: Any,
    external_id: str,
) -> None:
    provider, client = _provider()

    with pytest.raises(ProviderPayloadError):
        provider.fetch_title(media_type, external_id)

    assert client.calls == []


def test_fetch_list_maps_media_types_and_returns_refs() -> None:
    provider, client = _provider(
        {
            ("/tv/popular", "en-US"): {
                "results": [{"id": 1399}, {"id": "42"}],
                "total_pages": 3,
            },
            ("/movie/top_rated", "en-US"): {"results": [], "total_pages": 0},
        }
    )

    popular = provider.fetch_list("tv_show", "popular", 1)
    top_rated = provider.fetch_list("movie", "top_rated", 2)

    assert [(item.media_type, item.external_id) for item in popular.items] == [
        ("tv_show", "1399"),
        ("tv_show", "42"),
    ]
    assert popular.page == 1
    assert popular.total_pages == 3
    assert top_rated.items == ()
    assert top_rated.page == 2
    assert top_rated.total_pages == 1
    assert client.calls == [
        ("/tv/popular", {"language": "en-US", "page": 1}),
        ("/movie/top_rated", {"language": "en-US", "page": 2}),
    ]


@pytest.mark.parametrize(
    ("media_type", "list_name", "page"),
    [
        ("person", "popular", 1),
        ("movie", "now_playing", 1),
        ("movie", "popular", 0),
        ("tv_show", "top_rated", -1),
    ],
)
def test_fetch_list_rejects_invalid_arguments_without_requests(
    media_type: Any,
    list_name: Any,
    page: int,
) -> None:
    provider, client = _provider()

    with pytest.raises(ProviderPayloadError):
        provider.fetch_list(media_type, list_name, page)

    assert client.calls == []


def test_fetch_season_merges_english_and_persian_payloads() -> None:
    provider, client = _provider(
        {
            ("/tv/1399/season/1", "en-US"): {
                "season_number": 1,
                "name": "Season 1",
                "overview": "First season",
                "episodes": [
                    {
                        "episode_number": 1,
                        "name": "Pilot",
                        "overview": "Pilot overview",
                    }
                ],
            },
            ("/tv/1399/season/1", "fa-IR"): {
                "season_number": 1,
                "name": "فصل اول",
                "overview": "خلاصه فصل",
                "episodes": [
                    {
                        "episode_number": 1,
                        "name": "قسمت آزمایشی",
                        "overview": "خلاصه قسمت",
                    }
                ],
            },
        }
    )

    season = provider.fetch_season("1399", 1)

    assert season.name == "Season 1"
    assert {item.locale: item.text for item in season.translations} == {
        "en": "Season 1",
        "fa": "فصل اول",
    }
    episode = season.episodes[0]
    assert {item.locale: item.text for item in episode.translations} == {
        "en": "Pilot",
        "fa": "قسمت آزمایشی",
    }
    assert client.calls == [
        (
            "/tv/1399/season/1",
            {"language": "en-US", "append_to_response": "translations"},
        ),
        (
            "/tv/1399/season/1",
            {"language": "fa-IR", "append_to_response": "translations"},
        ),
    ]


def test_fetch_season_falls_back_to_english_when_fa_call_fails() -> None:
    provider, client = _provider(
        {
            ("/tv/1399/season/1", "en-US"): {
                "season_number": 1,
                "name": "Season 1",
                "episodes": [
                    {"episode_number": 1, "name": "Pilot"},
                ],
            },
            ("/tv/1399/season/1", "fa-IR"): ProviderRequestError(
                "TMDB request failed after HTTP 503."
            ),
        }
    )

    season = provider.fetch_season("1399", 1)

    assert season.name == "Season 1"
    assert [item.locale for item in season.translations] == ["en"]
    assert [item.locale for item in season.episodes[0].translations] == ["en"]
    assert len(client.calls) == 2


def test_fetch_season_raises_when_english_call_fails() -> None:
    provider, client = _provider(
        {
            ("/tv/1399/season/1", "en-US"): ProviderRequestError(
                "TMDB request failed after HTTP 503."
            ),
        }
    )

    with pytest.raises(ProviderRequestError):
        provider.fetch_season("1399", 1)

    assert len(client.calls) == 1


@pytest.mark.parametrize(
    ("external_id", "season_number"),
    [
        ("abc", 1),
        ("../1399", 1),
        ("", 0),
        ("1399", -1),
    ],
)
def test_fetch_season_rejects_invalid_inputs_without_requests(
    external_id: str,
    season_number: int,
) -> None:
    provider, client = _provider()

    with pytest.raises(ProviderPayloadError):
        provider.fetch_season(external_id, season_number)

    assert client.calls == []


def test_fetch_availability_requests_watch_providers_path() -> None:
    provider, client = _provider(
        {
            (
                "/movie/550/watch/providers",
                None,
            ): {
                "id": 550,
                "results": {
                    "US": {
                        "link": "https://www.themoviedb.org/movie/550/watch?locale=US",
                        "flatrate": [
                            {
                                "provider_id": 8,
                                "provider_name": "Netflix",
                                "logo_path": "/netflix.jpg",
                            }
                        ],
                    }
                },
            }
        }
    )

    availability = provider.fetch_availability("movie", "550", ("US",))

    assert client.calls == [("/movie/550/watch/providers", {})]
    assert len(availability.offers) == 1
    assert availability.offers[0].provider_name == "Netflix"
    assert availability.offers[0].deep_link_url == (
        "https://www.themoviedb.org/movie/550/watch?locale=US"
    )


def test_fetch_availability_validates_inputs_and_requires_configuration() -> None:
    provider, client = _provider({})
    for args in (
        ("movie", "abc", ("US",)),
        ("movie", "550", ()),
        ("movie", "550", ("us",)),
        ("movie", "550", ("USA",)),
    ):
        with pytest.raises(ProviderPayloadError):
            provider.fetch_availability(args[0], args[1], args[2])  # type: ignore[arg-type]
    assert client.calls == []

    unconfigured = TmdbProvider(None, image_base_url=IMAGE_BASE)
    with pytest.raises(ProviderNotConfiguredError, match="TMDB_API_KEY"):
        unconfigured.fetch_availability("movie", "550", ("US",))
