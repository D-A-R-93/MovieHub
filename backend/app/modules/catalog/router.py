from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response

from app.modules.catalog.dependencies import CatalogServiceDep
from app.modules.catalog.schemas import (
    EpisodePage,
    EpisodeSummary,
    ExternalRatingPage,
    GenrePage,
    GenreSummary,
    PersonCreditPage,
    PersonDetail,
    PersonPage,
    SeasonPage,
    SeasonSummary,
    TitleCreditPage,
    TitleDetail,
    TitlePage,
    VideoPage,
)

router = APIRouter(tags=["catalog"])

_CACHE_CONTROL = "public, max-age=60"

LocaleQuery = Annotated[Literal["fa", "en"], Query(description="Preferred translation locale.")]
LimitQuery = Annotated[int, Query(ge=1, le=100, description="Maximum number of items to return.")]
CursorQuery = Annotated[
    str | None,
    Query(max_length=512, description="Opaque cursor returned by a previous page."),
]


def _set_cache_headers(response: Response) -> None:
    response.headers["Cache-Control"] = _CACHE_CONTROL


@router.get("/titles", response_model=TitlePage)
async def list_titles(
    response: Response,
    service: CatalogServiceDep,
    locale: LocaleQuery = "fa",
    limit: LimitQuery = 20,
    cursor: CursorQuery = None,
) -> TitlePage:
    page = await service.list_titles(locale=locale, limit=limit, cursor=cursor)
    _set_cache_headers(response)
    return page


@router.get("/titles/{identifier}", response_model=TitleDetail)
async def get_title(
    identifier: str,
    response: Response,
    service: CatalogServiceDep,
    locale: LocaleQuery = "fa",
) -> TitleDetail:
    title = await service.get_title(identifier, locale=locale)
    _set_cache_headers(response)
    return title


@router.get("/titles/{identifier}/credits", response_model=TitleCreditPage)
async def list_title_credits(
    identifier: str,
    response: Response,
    service: CatalogServiceDep,
    locale: LocaleQuery = "fa",
    limit: LimitQuery = 20,
    cursor: CursorQuery = None,
) -> TitleCreditPage:
    page = await service.list_title_credits(
        identifier,
        locale=locale,
        limit=limit,
        cursor=cursor,
    )
    _set_cache_headers(response)
    return page


@router.get("/titles/{identifier}/external-ratings", response_model=ExternalRatingPage)
async def list_title_external_ratings(
    identifier: str,
    response: Response,
    service: CatalogServiceDep,
    limit: LimitQuery = 20,
    cursor: CursorQuery = None,
) -> ExternalRatingPage:
    page = await service.list_external_ratings(identifier, limit=limit, cursor=cursor)
    _set_cache_headers(response)
    return page


@router.get("/titles/{identifier}/videos", response_model=VideoPage)
async def list_title_videos(
    identifier: str,
    response: Response,
    service: CatalogServiceDep,
    limit: LimitQuery = 20,
    cursor: CursorQuery = None,
) -> VideoPage:
    page = await service.list_videos(identifier, limit=limit, cursor=cursor)
    _set_cache_headers(response)
    return page


@router.get("/movies", response_model=TitlePage)
async def list_movies(
    response: Response,
    service: CatalogServiceDep,
    locale: LocaleQuery = "fa",
    limit: LimitQuery = 20,
    cursor: CursorQuery = None,
) -> TitlePage:
    page = await service.list_titles(
        locale=locale,
        limit=limit,
        cursor=cursor,
        kind="movie",
    )
    _set_cache_headers(response)
    return page


@router.get("/movies/{identifier}", response_model=TitleDetail)
async def get_movie(
    identifier: str,
    response: Response,
    service: CatalogServiceDep,
    locale: LocaleQuery = "fa",
) -> TitleDetail:
    movie = await service.get_title(identifier, locale=locale, expected_kind="movie")
    _set_cache_headers(response)
    return movie


@router.get("/tv-shows", response_model=TitlePage)
async def list_tv_shows(
    response: Response,
    service: CatalogServiceDep,
    locale: LocaleQuery = "fa",
    limit: LimitQuery = 20,
    cursor: CursorQuery = None,
) -> TitlePage:
    page = await service.list_titles(
        locale=locale,
        limit=limit,
        cursor=cursor,
        kind="tv_show",
    )
    _set_cache_headers(response)
    return page


@router.get("/tv-shows/{identifier}", response_model=TitleDetail)
async def get_tv_show(
    identifier: str,
    response: Response,
    service: CatalogServiceDep,
    locale: LocaleQuery = "fa",
) -> TitleDetail:
    tv_show = await service.get_title(identifier, locale=locale, expected_kind="tv_show")
    _set_cache_headers(response)
    return tv_show


@router.get("/tv-shows/{identifier}/seasons", response_model=SeasonPage)
async def list_tv_show_seasons(
    identifier: str,
    response: Response,
    service: CatalogServiceDep,
    locale: LocaleQuery = "fa",
    limit: LimitQuery = 20,
    cursor: CursorQuery = None,
) -> SeasonPage:
    page = await service.list_seasons(
        identifier,
        locale=locale,
        limit=limit,
        cursor=cursor,
    )
    _set_cache_headers(response)
    return page


@router.get("/seasons/{season_id}", response_model=SeasonSummary)
async def get_season(
    season_id: uuid.UUID,
    response: Response,
    service: CatalogServiceDep,
    locale: LocaleQuery = "fa",
) -> SeasonSummary:
    season = await service.get_season(season_id, locale=locale)
    _set_cache_headers(response)
    return season


@router.get("/seasons/{season_id}/episodes", response_model=EpisodePage)
async def list_season_episodes(
    season_id: uuid.UUID,
    response: Response,
    service: CatalogServiceDep,
    locale: LocaleQuery = "fa",
    limit: LimitQuery = 20,
    cursor: CursorQuery = None,
) -> EpisodePage:
    page = await service.list_episodes(
        season_id,
        locale=locale,
        limit=limit,
        cursor=cursor,
    )
    _set_cache_headers(response)
    return page


@router.get("/episodes/{episode_id}", response_model=EpisodeSummary)
async def get_episode(
    episode_id: uuid.UUID,
    response: Response,
    service: CatalogServiceDep,
    locale: LocaleQuery = "fa",
) -> EpisodeSummary:
    episode = await service.get_episode(episode_id, locale=locale)
    _set_cache_headers(response)
    return episode


@router.get("/genres", response_model=GenrePage)
async def list_genres(
    response: Response,
    service: CatalogServiceDep,
    locale: LocaleQuery = "fa",
    limit: LimitQuery = 20,
    cursor: CursorQuery = None,
) -> GenrePage:
    page = await service.list_genres(locale=locale, limit=limit, cursor=cursor)
    _set_cache_headers(response)
    return page


@router.get("/genres/{identifier}", response_model=GenreSummary)
async def get_genre(
    identifier: str,
    response: Response,
    service: CatalogServiceDep,
    locale: LocaleQuery = "fa",
) -> GenreSummary:
    genre = await service.get_genre(identifier, locale=locale)
    _set_cache_headers(response)
    return genre


@router.get("/people", response_model=PersonPage)
async def list_people(
    response: Response,
    service: CatalogServiceDep,
    locale: LocaleQuery = "fa",
    limit: LimitQuery = 20,
    cursor: CursorQuery = None,
) -> PersonPage:
    page = await service.list_people(locale=locale, limit=limit, cursor=cursor)
    _set_cache_headers(response)
    return page


@router.get("/people/{identifier}", response_model=PersonDetail)
async def get_person(
    identifier: str,
    response: Response,
    service: CatalogServiceDep,
    locale: LocaleQuery = "fa",
) -> PersonDetail:
    person = await service.get_person(identifier, locale=locale)
    _set_cache_headers(response)
    return person


@router.get("/people/{identifier}/credits", response_model=PersonCreditPage)
async def list_person_credits(
    identifier: str,
    response: Response,
    service: CatalogServiceDep,
    locale: LocaleQuery = "fa",
    limit: LimitQuery = 20,
    cursor: CursorQuery = None,
) -> PersonCreditPage:
    page = await service.list_person_credits(
        identifier,
        locale=locale,
        limit=limit,
        cursor=cursor,
    )
    _set_cache_headers(response)
    return page
