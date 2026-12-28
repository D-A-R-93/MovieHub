from __future__ import annotations

import re
import unicodedata
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.time import utcnow
from app.integrations.provider import (
    AvailabilityProvider,
    MediaType,
    ProviderAvailability,
    ProviderError,
)
from app.integrations.tmdb.provider import create_tmdb_availability_provider
from app.modules.catalog.models import Title, TitleExternalId
from app.modules.streaming.links import allowed_https_url, https_url
from app.modules.streaming.models import StreamingProvider, StreamingSource

logger = structlog.get_logger(__name__)

_OFFER_TYPES = frozenset({"flatrate", "rent", "buy", "free", "ads"})
_QUALITIES = frozenset({"sd", "hd", "uhd", "unknown"})
_REGION_RE = re.compile(r"^[A-Z]{2}$")
_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_DEEP_LINK_PROVIDER = "deep_link"
_MAX_ERROR_SUMMARY_LENGTH = 2000
_MAX_ERROR_ENTRY_LENGTH = 300
_MAX_SLUG_LENGTH = 60


@dataclass
class _Counters:
    processed: int = 0
    created: int = 0
    updated: int = 0
    skipped: int = 0
    deactivated: int = 0
    failed: int = 0
    cursor: str | None = None


def _provider_slug(
    provider_name: str,
    provider_external_id: str,
    *,
    existing_slugs_by_external_id: dict[str, str],
) -> str:
    """Derive a stable lowercase slug from a provider display name.

    The same upstream provider id always maps to the same slug; different
    provider ids that slugify identically get a deterministic numeric suffix
    so their policy flags and sources never mix.
    """

    existing = existing_slugs_by_external_id.get(provider_external_id)
    if existing:
        return existing
    normalized = unicodedata.normalize("NFKD", provider_name)
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text).strip("-")
    if not slug:
        slug = f"provider-{provider_external_id}"
    slug = slug[:_MAX_SLUG_LENGTH].strip("-")
    if not _SLUG_RE.fullmatch(slug):
        slug = f"provider-{provider_external_id}"
    taken = set(existing_slugs_by_external_id.values())
    if slug in taken:
        suffix = re.sub(r"[^a-z0-9]", "", provider_external_id) or "x"
        base = slug[: _MAX_SLUG_LENGTH - len(suffix) - 1].strip("-")
        slug = f"{base}-{suffix}"
    return slug


def _normalize_regions(regions: Sequence[str]) -> tuple[str, ...]:
    normalized: list[str] = []
    for region in regions:
        candidate = str(region).strip().upper()
        if not _REGION_RE.fullmatch(candidate):
            raise ValueError(
                "Availability sync regions must be uppercase ISO 3166-1 alpha-2 codes."
            )
        if candidate not in normalized:
            normalized.append(candidate)
    if not normalized:
        raise ValueError("Availability sync requires at least one region.")
    return tuple(normalized)


def _format_item_error(title_id: uuid.UUID, exc: BaseException) -> str:
    if isinstance(exc, ProviderError):
        detail = f"{exc.code}: {exc.message}"
    else:
        detail = f"unexpected {type(exc).__name__}"
    return f"title:{title_id} {detail}"[:_MAX_ERROR_ENTRY_LENGTH]


class StreamingSyncService:
    """Idempotent streaming-availability ingestion from a metadata provider.

    Ingestion only stores provider-permitted links sourced from the configured
    metadata provider after validating them against the server-side host
    allowlist. It never scrapes, proxies, or fabricates playback URLs, and
    every ingested provider defaults to ``deep_link`` with
    ``watch_party_allowed = false``.
    """

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings

    async def sync(
        self,
        provider: AvailabilityProvider,
        *,
        regions: Sequence[str] | None = None,
    ) -> dict[str, Any]:
        resolved_regions = _normalize_regions(
            regions if regions is not None else self._settings.streaming_regions
        )
        base: dict[str, Any] = {
            "provider": provider.name,
            "regions": list(resolved_regions),
        }
        if not provider.is_configured():
            return {
                **base,
                "status": "not_configured",
                "message": (
                    "Availability provider is not configured. Set TMDB_API_KEY in the "
                    "server environment to enable streaming availability sync."
                ),
                "items_processed": 0,
                "items_created": 0,
                "items_updated": 0,
                "items_skipped": 0,
                "items_deactivated": 0,
                "items_failed": 0,
                "error_summary": None,
            }

        refs = await self._load_refs(provider.name)
        counters = _Counters()
        errors: list[str] = []
        slug_by_external_id: dict[str, str] = {}

        for title_id, media_type, external_id in refs:
            counters.processed += 1
            counters.cursor = f"{media_type}:{external_id}"
            try:
                availability = provider.fetch_availability(
                    media_type,
                    external_id,
                    resolved_regions,
                )
                if availability.media_type != media_type or availability.external_id != external_id:
                    raise ProviderError(
                        "Availability provider response does not match the requested title."
                    )
                await self._apply_availability(
                    title_id=title_id,
                    availability=availability,
                    regions=resolved_regions,
                    slug_by_external_id=slug_by_external_id,
                    counters=counters,
                    errors=errors,
                )
                await self._session.commit()
            except Exception as exc:
                await self._session.rollback()
                counters.failed += 1
                errors.append(_format_item_error(title_id, exc))
                logger.warning(
                    "streaming_availability_item_failed",
                    provider=provider.name,
                    title_id=str(title_id),
                    media_type=media_type,
                    external_id=external_id,
                    error_type=type(exc).__name__,
                    error_code=getattr(exc, "code", None),
                )

        status = "succeeded"
        if counters.failed > 0 or errors:
            status = "partial" if counters.created + counters.updated > 0 else "failed"
        error_summary = "; ".join(errors)[:_MAX_ERROR_SUMMARY_LENGTH] or None
        result: dict[str, Any] = {
            **base,
            "status": status,
            "items_processed": counters.processed,
            "items_created": counters.created,
            "items_updated": counters.updated,
            "items_skipped": counters.skipped,
            "items_deactivated": counters.deactivated,
            "items_failed": counters.failed,
            "error_summary": error_summary,
        }
        logger.info(
            "streaming_availability_sync_finished",
            provider=provider.name,
            status=status,
            items_processed=counters.processed,
            items_created=counters.created,
            items_updated=counters.updated,
            items_skipped=counters.skipped,
            items_deactivated=counters.deactivated,
            items_failed=counters.failed,
        )
        return result

    async def _load_refs(
        self,
        provider_name: str,
    ) -> list[tuple[uuid.UUID, MediaType, str]]:
        stmt = (
            select(
                TitleExternalId.title_id, TitleExternalId.media_type, TitleExternalId.external_id
            )
            .join(Title, Title.id == TitleExternalId.title_id)
            .where(
                TitleExternalId.provider == provider_name,
                Title.deleted_at.is_(None),
            )
            .order_by(
                TitleExternalId.media_type.asc(),
                TitleExternalId.external_id.asc(),
                TitleExternalId.title_id.asc(),
            )
        )
        rows = (await self._session.execute(stmt)).all()
        refs: list[tuple[uuid.UUID, MediaType, str]] = []
        seen: set[tuple[uuid.UUID, str, str]] = set()
        for raw_title_id, raw_media_type, raw_external_id in rows:
            if raw_media_type not in {"movie", "tv_show"}:
                continue
            media_type: MediaType = "movie" if raw_media_type == "movie" else "tv_show"
            external_id = str(raw_external_id)
            if not re.fullmatch(r"[0-9]+", external_id):
                continue
            title_id = await self._canonical_title_id(raw_title_id)
            if title_id is None:
                continue
            dedupe_key = (title_id, media_type, external_id)
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            refs.append((title_id, media_type, external_id))
        return refs

    async def _canonical_title_id(self, title_id: uuid.UUID) -> uuid.UUID | None:
        current = await self._session.get(Title, title_id)
        seen: set[uuid.UUID] = set()
        while current is not None:
            if current.id in seen:
                return None
            seen.add(current.id)
            if current.merged_into_title_id is None:
                if current.deleted_at is not None:
                    return None
                return current.id
            current = await self._session.get(Title, current.merged_into_title_id)
        return None

    async def _apply_availability(
        self,
        *,
        title_id: uuid.UUID,
        availability: ProviderAvailability,
        regions: tuple[str, ...],
        slug_by_external_id: dict[str, str],
        counters: _Counters,
        errors: list[str],
    ) -> None:
        now = utcnow()
        offers_by_region: dict[str, list[Any]] = {region: [] for region in regions}
        for offer in availability.offers:
            region = str(offer.region).strip().upper()
            if region not in offers_by_region:
                counters.skipped += 1
                continue
            if offer.offer_type not in _OFFER_TYPES:
                counters.skipped += 1
                errors.append(
                    f"title:{title_id} invalid offer type {offer.offer_type!r}"[
                        :_MAX_ERROR_ENTRY_LENGTH
                    ]
                )
                continue
            quality = offer.quality if offer.quality in _QUALITIES else "unknown"
            deep_link = allowed_https_url(
                offer.deep_link_url,
                self._settings.streaming_allowed_deep_link_hosts,
            )
            if deep_link is None:
                counters.skipped += 1
                errors.append(
                    (
                        f"title:{title_id} rejected unvalidated deep link for provider "
                        f"{offer.provider_name!r}"
                    )[:_MAX_ERROR_ENTRY_LENGTH]
                )
                continue
            offers_by_region[region].append((offer, quality, deep_link))

        for region in regions:
            await self._deactivate_title_level_sources(title_id, region, counters)
            seen_keys: set[tuple[str, str, str]] = set()
            for offer, quality, deep_link in offers_by_region[region]:
                slug = _provider_slug(
                    offer.provider_name,
                    str(offer.provider_external_id),
                    existing_slugs_by_external_id=slug_by_external_id,
                )
                provider_row = await self._ensure_provider(
                    slug=slug,
                    name=offer.provider_name,
                    logo_url=offer.provider_logo_url,
                )
                if provider_row is None or not provider_row.is_active:
                    counters.skipped += 1
                    continue
                if provider_row.integration_type != _DEEP_LINK_PROVIDER:
                    # Non-deep-link providers are managed by their own adapter
                    # and must not be overwritten by metadata ingestion.
                    counters.skipped += 1
                    continue
                slug_by_external_id[str(offer.provider_external_id)] = provider_row.slug
                natural_key = (
                    str(provider_row.id),
                    offer.offer_type,
                    quality,
                )
                if natural_key in seen_keys:
                    counters.skipped += 1
                    continue
                seen_keys.add(natural_key)

                existing = (
                    await self._session.execute(
                        select(StreamingSource).where(
                            StreamingSource.provider_id == provider_row.id,
                            StreamingSource.title_id == title_id,
                            StreamingSource.season_id.is_(None),
                            StreamingSource.episode_id.is_(None),
                            StreamingSource.region == region,
                            StreamingSource.offer_type == offer.offer_type,
                            StreamingSource.quality == quality,
                        )
                    )
                ).scalar_one_or_none()
                if existing is None:
                    self._session.add(
                        StreamingSource(
                            provider_id=provider_row.id,
                            title_id=title_id,
                            season_id=None,
                            episode_id=None,
                            region=region,
                            offer_type=offer.offer_type,
                            quality=quality,
                            deep_link_url=deep_link,
                            last_verified_at=now,
                            is_active=True,
                        )
                    )
                    counters.created += 1
                else:
                    existing.deep_link_url = deep_link
                    existing.last_verified_at = now
                    existing.is_active = True
                    counters.updated += 1
            await self._session.flush()

    async def _deactivate_title_level_sources(
        self,
        title_id: uuid.UUID,
        region: str,
        counters: _Counters,
    ) -> None:
        deep_link_provider_ids = select(StreamingProvider.id).where(
            StreamingProvider.integration_type == _DEEP_LINK_PROVIDER
        )
        active_rows = (
            (
                await self._session.execute(
                    select(StreamingSource).where(
                        StreamingSource.title_id == title_id,
                        StreamingSource.region == region,
                        StreamingSource.season_id.is_(None),
                        StreamingSource.episode_id.is_(None),
                        StreamingSource.is_active.is_(True),
                        StreamingSource.provider_id.in_(deep_link_provider_ids),
                    )
                )
            )
            .scalars()
            .all()
        )
        for row in active_rows:
            row.is_active = False
            counters.deactivated += 1
        if active_rows:
            await self._session.flush()

    async def _ensure_provider(
        self,
        *,
        slug: str,
        name: str,
        logo_url: str | None,
    ) -> StreamingProvider | None:
        clean_name = name.strip()[:120]
        if not clean_name:
            return None
        safe_logo = https_url(logo_url) if logo_url is not None else None
        existing = (
            await self._session.execute(
                select(StreamingProvider).where(StreamingProvider.slug == slug)
            )
        ).scalar_one_or_none()
        if existing is None:
            provider_row = StreamingProvider(
                slug=slug,
                name=clean_name,
                logo_url=safe_logo,
                homepage_url=None,
                integration_type=_DEEP_LINK_PROVIDER,
                watch_party_allowed=False,
                is_active=True,
            )
            self._session.add(provider_row)
            await self._session.flush()
            return provider_row
        # Existing policy flags (integration_type, watch_party_allowed,
        # is_active) are operator-owned and preserved across syncs.
        existing.name = clean_name
        if safe_logo is not None:
            existing.logo_url = safe_logo
        return existing


async def run_availability_sync(
    session: AsyncSession,
    settings: Settings,
    *,
    provider: AvailabilityProvider | None = None,
    regions: Sequence[str] | None = None,
) -> dict[str, Any]:
    resolved_provider = provider or create_tmdb_availability_provider(settings)
    service = StreamingSyncService(session, settings)
    return await service.sync(resolved_provider, regions=regions)


__all__ = ["StreamingSyncService", "run_availability_sync"]
