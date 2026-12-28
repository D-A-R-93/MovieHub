from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

MediaKind = Literal["movie", "tv_show"]


class CatalogSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class GenreSummary(CatalogSchema):
    id: uuid.UUID
    slug: str
    name: str
    localized_locale: str


class MovieDetails(CatalogSchema):
    runtime_minutes: int | None
    budget: int | None
    revenue: int | None


class TvShowDetails(CatalogSchema):
    last_air_date: date | None
    number_of_seasons: int | None
    number_of_episodes: int | None
    in_production: bool


class TitleSummary(CatalogSchema):
    id: uuid.UUID
    kind: MediaKind
    slug: str
    title: str
    original_title: str
    original_language: str
    status: str
    first_release_date: date | None
    popularity: float
    vote_average: float
    vote_count: int
    poster_url: str | None
    backdrop_url: str | None
    overview: str | None
    tagline: str | None
    localized_locale: str


class TitleDetail(TitleSummary):
    genres: list[GenreSummary]
    movie: MovieDetails | None
    tv_show: TvShowDetails | None


class PersonSummary(CatalogSchema):
    id: uuid.UUID
    slug: str
    name: str
    original_name: str
    localized_locale: str
    known_for_department: str | None
    profile_url: str | None
    popularity: float


class PersonDetail(PersonSummary):
    biography: str | None
    birthday: date | None
    deathday: date | None
    place_of_birth: str | None


class SeasonSummary(CatalogSchema):
    id: uuid.UUID
    title_id: uuid.UUID
    season_number: int
    name: str
    overview: str | None
    localized_locale: str
    air_date: date | None
    episode_count: int | None
    poster_url: str | None


class EpisodeSummary(CatalogSchema):
    id: uuid.UUID
    title_id: uuid.UUID
    season_id: uuid.UUID
    season_number: int
    episode_number: int
    name: str
    overview: str | None
    localized_locale: str
    air_date: date | None
    runtime_minutes: int | None
    still_url: str | None


class CreditPerson(CatalogSchema):
    id: uuid.UUID
    slug: str
    name: str
    localized_locale: str
    profile_url: str | None


class CreditTitle(CatalogSchema):
    id: uuid.UUID
    kind: MediaKind
    slug: str
    title: str
    localized_locale: str
    poster_url: str | None
    first_release_date: date | None


class TitleCreditItem(CatalogSchema):
    id: uuid.UUID
    credit_type: str
    character_name: str | None
    job: str | None
    department: str | None
    billing_order: int | None
    person: CreditPerson


class PersonCreditItem(CatalogSchema):
    id: uuid.UUID
    credit_type: str
    character_name: str | None
    job: str | None
    department: str | None
    billing_order: int | None
    title: CreditTitle


class ExternalRatingItem(CatalogSchema):
    provider: str
    score: float
    max_score: float
    vote_count: int | None
    source_url: str | None
    fetched_at: datetime


class VideoItem(CatalogSchema):
    id: uuid.UUID
    provider: str
    external_video_id: str
    video_type: str
    name: str | None
    language: str | None
    is_official: bool
    published_at: datetime | None
    thumbnail_url: str | None


class TitlePage(CatalogSchema):
    items: list[TitleSummary]
    next_cursor: str | None


class GenrePage(CatalogSchema):
    items: list[GenreSummary]
    next_cursor: str | None


class PersonPage(CatalogSchema):
    items: list[PersonSummary]
    next_cursor: str | None


class SeasonPage(CatalogSchema):
    items: list[SeasonSummary]
    next_cursor: str | None


class EpisodePage(CatalogSchema):
    items: list[EpisodeSummary]
    next_cursor: str | None


class TitleCreditPage(CatalogSchema):
    items: list[TitleCreditItem]
    next_cursor: str | None


class PersonCreditPage(CatalogSchema):
    items: list[PersonCreditItem]
    next_cursor: str | None


class ExternalRatingPage(CatalogSchema):
    items: list[ExternalRatingItem]
    next_cursor: str | None


class VideoPage(CatalogSchema):
    items: list[VideoItem]
    next_cursor: str | None
