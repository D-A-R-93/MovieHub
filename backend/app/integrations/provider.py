from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Protocol

MediaType = Literal["movie", "tv_show"]
ListName = Literal["popular", "top_rated"]
CreditType = Literal["cast", "crew"]
OfferType = Literal["flatrate", "rent", "buy", "free", "ads"]
AvailabilityQuality = Literal["sd", "hd", "uhd", "unknown"]


class ProviderError(Exception):
    """Base error for metadata provider failures.

    Messages are safe to persist and log: callers must never include API keys,
    raw response bodies, or request URLs containing credentials.
    """

    code = "provider_error"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class ProviderNotConfiguredError(ProviderError):
    code = "not_configured"

    def __init__(self, message: str = "Catalog provider is not configured.") -> None:
        super().__init__(message)


class ProviderRequestError(ProviderError):
    code = "request_failed"


class ProviderNotFoundError(ProviderError):
    code = "not_found"


class ProviderPayloadError(ProviderError):
    code = "invalid_payload"


@dataclass(frozen=True)
class ProviderTitleRef:
    media_type: MediaType
    external_id: str


@dataclass(frozen=True)
class ProviderListPage:
    items: tuple[ProviderTitleRef, ...]
    page: int
    total_pages: int


@dataclass(frozen=True)
class ProviderTitleTranslation:
    locale: str
    title: str
    overview: str | None = None
    tagline: str | None = None


@dataclass(frozen=True)
class ProviderTextTranslation:
    locale: str
    text: str
    overview: str | None = None


@dataclass(frozen=True)
class ProviderGenre:
    external_id: str
    name: str


@dataclass(frozen=True)
class ProviderCredit:
    person_external_id: str
    name: str
    known_for_department: str | None
    profile_url: str | None
    popularity: Decimal
    credit_type: CreditType
    character_name: str | None
    job: str | None
    department: str | None
    billing_order: int | None


@dataclass(frozen=True)
class ProviderVideo:
    provider: str
    external_video_id: str
    video_type: str
    name: str | None
    language: str | None
    is_official: bool
    published_at: datetime | None
    thumbnail_url: str | None


@dataclass(frozen=True)
class ProviderSeasonRef:
    season_number: int
    name: str
    overview: str | None
    air_date: date | None
    episode_count: int | None
    poster_url: str | None


@dataclass(frozen=True)
class ProviderEpisode:
    episode_number: int
    translations: tuple[ProviderTextTranslation, ...]
    air_date: date | None
    runtime_minutes: int | None
    still_url: str | None


@dataclass(frozen=True)
class ProviderSeason:
    season_number: int
    name: str
    overview: str | None
    air_date: date | None
    episode_count: int | None
    poster_url: str | None
    translations: tuple[ProviderTextTranslation, ...]
    episodes: tuple[ProviderEpisode, ...]


@dataclass(frozen=True)
class ProviderTitle:
    media_type: MediaType
    external_id: str
    original_title: str
    original_language: str
    status: str
    first_release_date: date | None
    popularity: Decimal
    vote_average: Decimal
    vote_count: int
    poster_url: str | None
    backdrop_url: str | None
    translations: tuple[ProviderTitleTranslation, ...]
    genres: tuple[ProviderGenre, ...]
    credits: tuple[ProviderCredit, ...]
    videos: tuple[ProviderVideo, ...]
    imdb_id: str | None
    runtime_minutes: int | None = None
    budget: int | None = None
    revenue: int | None = None
    last_air_date: date | None = None
    number_of_seasons: int | None = None
    number_of_episodes: int | None = None
    in_production: bool = False
    seasons: tuple[ProviderSeasonRef, ...] = ()


class CatalogProvider(Protocol):
    """Metadata provider contract used by catalog sync.

    Implementations must be server-side only and must never expose credentials
    through errors, logs, or returned metadata.
    """

    name: str

    def is_configured(self) -> bool: ...

    def fetch_list(
        self,
        media_type: MediaType,
        list_name: ListName,
        page: int,
    ) -> ProviderListPage: ...

    def fetch_title(self, media_type: MediaType, external_id: str) -> ProviderTitle: ...

    def fetch_season(self, external_id: str, season_number: int) -> ProviderSeason: ...


@dataclass(frozen=True)
class ProviderAvailabilityOffer:
    provider_external_id: str
    provider_name: str
    provider_logo_url: str | None
    region: str
    offer_type: OfferType
    quality: AvailabilityQuality
    deep_link_url: str


@dataclass(frozen=True)
class ProviderAvailability:
    media_type: MediaType
    external_id: str
    offers: tuple[ProviderAvailabilityOffer, ...]


class AvailabilityProvider(Protocol):
    """Availability metadata contract used by streaming ingestion.

    Implementations return only provider-permitted links sourced from an
    authorized metadata provider. They must never scrape, proxy, or fabricate
    playback URLs.
    """

    name: str

    def is_configured(self) -> bool: ...

    def fetch_availability(
        self,
        media_type: MediaType,
        external_id: str,
        regions: Sequence[str],
    ) -> ProviderAvailability: ...
