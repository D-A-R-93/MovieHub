from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.config import Settings
from app.db.engine import create_database_engine
from app.db.session import create_session_factory
from app.integrations.provider import (
    AvailabilityQuality,
    MediaType,
    OfferType,
    ProviderAvailability,
    ProviderAvailabilityOffer,
)
from app.modules.catalog.repository import CatalogRepository
from app.modules.catalog.sync import CatalogSyncService
from app.modules.streaming.repository import StreamingRepository
from app.modules.streaming.service import StreamingService
from app.modules.streaming.sync import run_availability_sync
from tests.integration.catalog_helpers import base_catalog_provider
from tests.integration.helpers import fetch_all, run_async

TMDB_HOST_LINK_MOVIE = "https://www.themoviedb.org/movie/550/watch?locale=US"
TMDB_HOST_LINK_MOVIE_IR = "https://www.themoviedb.org/movie/550/watch?locale=IR"
TMDB_HOST_LINK_MOVIE_DE = "https://www.themoviedb.org/movie/550/watch?locale=DE"
TMDB_HOST_LINK_TV = "https://www.themoviedb.org/tv/1399/watch?locale=US"


def offer(
    provider_name: str,
    *,
    provider_external_id: str = "8",
    region: str = "US",
    offer_type: OfferType = "flatrate",
    quality: AvailabilityQuality = "unknown",
    deep_link_url: str = TMDB_HOST_LINK_MOVIE,
    provider_logo_url: str | None = "https://image.tmdb.org/t/p/w92/netflix.jpg",
) -> ProviderAvailabilityOffer:
    return ProviderAvailabilityOffer(
        provider_external_id=provider_external_id,
        provider_name=provider_name,
        provider_logo_url=provider_logo_url,
        region=region,
        offer_type=offer_type,
        quality=quality,
        deep_link_url=deep_link_url,
    )


class FakeAvailabilityProvider:
    name = "tmdb"

    def __init__(self, *, configured: bool = True) -> None:
        self.configured = configured
        self.offers: dict[tuple[MediaType, str], tuple[ProviderAvailabilityOffer, ...]] = {}
        self.failures: dict[tuple[MediaType, str], Exception] = {}
        self.calls: list[tuple[MediaType, str, tuple[str, ...]]] = []

    def set_offers(
        self,
        media_type: MediaType,
        external_id: str,
        offers: Sequence[ProviderAvailabilityOffer],
    ) -> None:
        self.offers[(media_type, external_id)] = tuple(offers)

    def fail(self, media_type: MediaType, external_id: str, exc: Exception) -> None:
        self.failures[(media_type, external_id)] = exc

    def is_configured(self) -> bool:
        return self.configured

    def fetch_availability(
        self,
        media_type: MediaType,
        external_id: str,
        regions: Sequence[str],
    ) -> ProviderAvailability:
        requested = tuple(regions)
        self.calls.append((media_type, external_id, requested))
        failure = self.failures.get((media_type, external_id))
        if failure is not None:
            raise failure
        offers = self.offers.get((media_type, external_id), ())
        return ProviderAvailability(
            media_type=media_type,
            external_id=external_id,
            offers=tuple(item for item in offers if item.region in requested),
        )


async def _sync_catalog_async(settings: Settings) -> None:
    engine = create_database_engine(settings)
    factory: async_sessionmaker[Any] = create_session_factory(engine)
    try:
        async with factory() as session:
            result = await CatalogSyncService(session, settings).sync(
                base_catalog_provider(),
                "incremental",
            )
            assert result["status"] == "succeeded", result
    finally:
        await engine.dispose()


def seed_catalog(settings: Settings) -> None:
    """Sync Fight Club (movie, TMDB 550) and Breaking Bad (TV, TMDB 1399)."""

    run_async(_sync_catalog_async(settings))


async def _availability_async(
    settings: Settings,
    provider: FakeAvailabilityProvider,
    regions: Sequence[str] | None,
) -> dict[str, Any]:
    engine = create_database_engine(settings)
    factory: async_sessionmaker[Any] = create_session_factory(engine)
    try:
        async with factory() as session:
            return await run_availability_sync(
                session,
                settings,
                provider=provider,
                regions=regions,
            )
    finally:
        await engine.dispose()


def run_availability(
    settings: Settings,
    provider: FakeAvailabilityProvider,
    regions: Sequence[str] | None = None,
) -> dict[str, Any]:
    return run_async(_availability_async(settings, provider, regions))


async def _service_async(
    settings: Settings,
    callback: Any,
    registry: Any = None,
) -> Any:
    engine = create_database_engine(settings)
    factory: async_sessionmaker[Any] = create_session_factory(engine)
    try:
        async with factory() as session:
            service = StreamingService(
                StreamingRepository(session),
                CatalogRepository(session),
                settings,
                registry=registry,
            )
            result = await callback(service, session)
            await session.commit()
            return result
    finally:
        await engine.dispose()


def run_service(
    settings: Settings,
    callback: Any,
    registry: Any = None,
) -> Any:
    """Run a callback with a committed ``StreamingService`` + session."""

    return run_async(_service_async(settings, callback, registry))


def catalog_ids(settings: Settings) -> dict[str, Any]:
    titles = {
        row["slug"]: row
        for row in fetch_all(
            settings.database_url,
            "SELECT id, slug, kind FROM titles",
        )
    }
    seasons = fetch_all(
        settings.database_url,
        "SELECT id, title_id, season_number FROM seasons ORDER BY season_number",
    )
    episodes = fetch_all(
        settings.database_url,
        "SELECT e.id, e.season_id, e.episode_number, s.title_id "
        "FROM episodes e JOIN seasons s ON s.id = e.season_id "
        "ORDER BY s.season_number, e.episode_number",
    )
    return {
        "fight_club": titles["fight-club-movie-550"],
        "breaking_bad": titles["breaking-bad-tv-1399"],
        "seasons": seasons,
        "episodes": episodes,
    }
