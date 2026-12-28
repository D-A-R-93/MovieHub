from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

import structlog

from app.core.config import Settings
from app.integrations.provider import (
    AvailabilityProvider,
    CatalogProvider,
    ListName,
    MediaType,
    ProviderAvailability,
    ProviderError,
    ProviderListPage,
    ProviderNotConfiguredError,
    ProviderPayloadError,
    ProviderSeason,
    ProviderTitle,
    ProviderTitleRef,
)
from app.integrations.tmdb.client import TmdbHttpClient
from app.integrations.tmdb.mapping import (
    parse_list_payload,
    parse_season_payload,
    parse_title_payload,
    parse_watch_providers_payload,
)

logger = structlog.get_logger(__name__)

_PROVIDER_NAME = "tmdb"
_NUMERIC_ID = re.compile(r"^[0-9]+$")
_DETAIL_APPEND = "translations,credits,videos,external_ids"
_SEASON_APPEND = "translations"


class TmdbProvider:
    """TMDB implementation of the catalog provider interface."""

    name = _PROVIDER_NAME

    def __init__(self, client: TmdbHttpClient | None, *, image_base_url: str) -> None:
        self._client = client
        self._image_base_url = image_base_url

    @classmethod
    def from_settings(cls, settings: Settings) -> TmdbProvider:
        client: TmdbHttpClient | None = None
        if settings.tmdb_api_key is not None:
            client = TmdbHttpClient(
                api_key=settings.tmdb_api_key.get_secret_value(),
                base_url=settings.tmdb_base_url,
                timeout_seconds=settings.tmdb_timeout_seconds,
                max_retries=settings.tmdb_max_retries,
                retry_backoff_seconds=settings.tmdb_retry_backoff_seconds,
                min_request_interval_seconds=settings.tmdb_min_request_interval_seconds,
            )
        return cls(client, image_base_url=settings.tmdb_image_base_url)

    def is_configured(self) -> bool:
        return self._client is not None

    def _require_client(self) -> TmdbHttpClient:
        if self._client is None:
            raise ProviderNotConfiguredError(
                "TMDB_API_KEY is not configured; catalog sync cannot run."
            )
        return self._client

    def fetch_list(
        self,
        media_type: MediaType,
        list_name: ListName,
        page: int,
    ) -> ProviderListPage:
        client = self._require_client()
        if media_type not in {"movie", "tv_show"}:
            raise ProviderPayloadError("Unsupported media type for TMDB list.")
        if list_name not in {"popular", "top_rated"}:
            raise ProviderPayloadError("Unsupported list name for TMDB.")
        if page < 1:
            raise ProviderPayloadError("TMDB list page must be at least 1.")
        tmdb_media_type = "movie" if media_type == "movie" else "tv"
        payload = client.get_json(
            f"/{tmdb_media_type}/{list_name}",
            {"language": "en-US", "page": page},
        )
        external_ids, total_pages = parse_list_payload(payload, media_type=media_type)
        return ProviderListPage(
            items=tuple(
                ProviderTitleRef(media_type=media_type, external_id=external_id)
                for external_id in external_ids
            ),
            page=page,
            total_pages=total_pages,
        )

    def fetch_title(self, media_type: MediaType, external_id: str) -> ProviderTitle:
        client = self._require_client()
        if media_type not in {"movie", "tv_show"}:
            raise ProviderPayloadError("Unsupported media type for TMDB title.")
        _validate_external_id(external_id)
        tmdb_media_type = "movie" if media_type == "movie" else "tv"
        payload = client.get_json(
            f"/{tmdb_media_type}/{external_id}",
            {"language": "en-US", "append_to_response": _DETAIL_APPEND},
        )
        return parse_title_payload(
            payload,
            media_type=media_type,
            image_base_url=self._image_base_url,
        )

    def fetch_availability(
        self,
        media_type: MediaType,
        external_id: str,
        regions: Sequence[str],
    ) -> ProviderAvailability:
        client = self._require_client()
        if media_type not in {"movie", "tv_show"}:
            raise ProviderPayloadError("Unsupported media type for TMDB availability.")
        _validate_external_id(external_id)
        normalized_regions = tuple(regions)
        if not normalized_regions or any(
            not re.fullmatch(r"[A-Z]{2}", region) for region in normalized_regions
        ):
            raise ProviderPayloadError(
                "TMDB availability regions must be uppercase ISO alpha-2 codes."
            )
        tmdb_media_type = "movie" if media_type == "movie" else "tv"
        payload = client.get_json(f"/{tmdb_media_type}/{external_id}/watch/providers")
        return parse_watch_providers_payload(
            payload,
            media_type=media_type,
            external_id=external_id,
            regions=normalized_regions,
            image_base_url=self._image_base_url,
        )

    def fetch_season(self, external_id: str, season_number: int) -> ProviderSeason:
        client = self._require_client()
        _validate_external_id(external_id)
        if season_number < 0:
            raise ProviderPayloadError("TMDB season number cannot be negative.")
        path = f"/tv/{external_id}/season/{season_number}"
        payload = client.get_json(
            path,
            {"language": "en-US", "append_to_response": _SEASON_APPEND},
        )
        fa_payload: dict[str, Any] | None = None
        try:
            fa_payload = client.get_json(
                path,
                {"language": "fa-IR", "append_to_response": _SEASON_APPEND},
            )
        except ProviderError as exc:
            # Persian season/episode text is optional enrichment; English data
            # remains authoritative when the optional translation call fails.
            logger.warning(
                "tmdb_fa_season_unavailable",
                season_number=season_number,
                error_code=exc.code,
                error_type=type(exc).__name__,
            )
        return parse_season_payload(
            payload,
            image_base_url=self._image_base_url,
            fa_payload=fa_payload,
        )


def _validate_external_id(external_id: str) -> None:
    if not _NUMERIC_ID.fullmatch(external_id):
        raise ProviderPayloadError("TMDB external identifier must be numeric.")


def create_tmdb_provider(settings: Settings) -> CatalogProvider:
    return TmdbProvider.from_settings(settings)


def create_tmdb_availability_provider(settings: Settings) -> AvailabilityProvider:
    return TmdbProvider.from_settings(settings)
