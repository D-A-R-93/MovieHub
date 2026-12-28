from __future__ import annotations

import re
import uuid
from datetime import date
from typing import cast

from app.core.config import Settings
from app.core.errors import AppError
from app.core.time import utcnow
from app.integrations.streaming import (
    PartnerAdapterRegistry,
    get_default_partner_registry,
)
from app.modules.catalog.models import Title
from app.modules.catalog.repository import CatalogRepository
from app.modules.streaming.links import allowed_https_url, https_url
from app.modules.streaming.models import StreamingProvider, StreamingSource, Subtitle
from app.modules.streaming.policy import PlaybackPolicy, resolve_playback_policy
from app.modules.streaming.repository import StreamingRepository
from app.modules.streaming.schemas import (
    AvailabilityOfferItem,
    AvailabilityProviderSummary,
    AvailabilityQuality,
    AvailabilityResponse,
    IntegrationType,
    OfferType,
    PlaybackPolicySchema,
    PublicSubtitleSource,
    SubtitleFormat,
    SubtitleItem,
    SubtitleListResponse,
)

_OFFER_TYPES = frozenset({"flatrate", "rent", "buy", "free", "ads"})
_QUALITIES = frozenset({"sd", "hd", "uhd", "unknown"})
_INTEGRATION_TYPES = frozenset({"deep_link", "partner_api", "manual"})
_SUBTITLE_FORMATS = frozenset({"vtt", "srt"})
_SUBTITLE_SOURCES = frozenset({"provider", "licensed", "user"})
_AUTHORIZED_SUBTITLE_SOURCES = frozenset({"provider", "licensed"})
_REGION_RE = re.compile(r"^[A-Z]{2}$")
_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_LANGUAGE_RE = re.compile(r"^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{1,8})*$")
_MAX_PROVIDER_SLUG_LENGTH = 60
_MAX_PROVIDER_NAME_LENGTH = 120
_MAX_SUBTITLE_LABEL_LENGTH = 120
_MAX_SUBTITLE_LANGUAGE_LENGTH = 10


def _title_not_found() -> AppError:
    return AppError(404, "not_found", "Title not found.")


def _invalid_query(message: str) -> AppError:
    return AppError(422, "validation_error", message)


def _normalize_region(region: str) -> str:
    candidate = region.strip().upper()
    if not _REGION_RE.fullmatch(candidate):
        raise ValueError("Streaming region must be an uppercase ISO 3166-1 alpha-2 code.")
    return candidate


def _validate_offer_type(value: str) -> OfferType:
    if value not in _OFFER_TYPES:
        raise ValueError(f"Unsupported streaming offer type: {value!r}")
    return cast(OfferType, value)


def _validate_quality(value: str) -> AvailabilityQuality:
    if value not in _QUALITIES:
        raise ValueError(f"Unsupported streaming quality: {value!r}")
    return cast(AvailabilityQuality, value)


def _validate_integration_type(value: str) -> IntegrationType:
    if value not in _INTEGRATION_TYPES:
        raise ValueError(f"Unsupported streaming integration type: {value!r}")
    return cast(IntegrationType, value)


def _validate_optional_https_url(value: str | None, field_name: str) -> str | None:
    if value is None:
        return None
    clean = https_url(value)
    if clean is None:
        raise ValueError(f"{field_name} must be a clean HTTPS URL.")
    return clean


class StreamingService:
    """Availability and subtitle reads plus policy-enforcing write helpers.

    Public reads only return authorized, policy-permitted rows: active
    providers, active in-window sources with allowlisted deep links, and
    provider/licensed subtitles on allowlisted hosts. Writes enforce the
    service invariants that the database constraints cannot express.
    """

    def __init__(
        self,
        repository: StreamingRepository,
        catalog_repository: CatalogRepository,
        settings: Settings,
        *,
        registry: PartnerAdapterRegistry | None = None,
    ) -> None:
        self._repo = repository
        self._catalog = catalog_repository
        self._settings = settings
        self._registry = registry or get_default_partner_registry()

    async def _get_canonical_title(self, identifier: str) -> Title:
        record = await self._catalog.get_title_by_identifier(identifier)
        if record is None:
            raise _title_not_found()
        canonical = await self._catalog.resolve_title_alias(record.id)
        if canonical is None or canonical.deleted_at is not None:
            raise _title_not_found()
        return canonical

    async def list_availability(
        self,
        identifier: str,
        *,
        region: str | None = None,
        offer_type: str | None = None,
        quality: str | None = None,
        season_id: uuid.UUID | None = None,
        episode_id: uuid.UUID | None = None,
    ) -> AvailabilityResponse:
        if season_id is not None and episode_id is not None:
            raise _invalid_query("Specify either season_id or episode_id, not both.")
        resolved_region = region if region is not None else self._settings.default_streaming_region
        try:
            resolved_region = _normalize_region(resolved_region)
            if offer_type is not None:
                _validate_offer_type(offer_type)
            if quality is not None:
                _validate_quality(quality)
        except ValueError as exc:
            raise _invalid_query(str(exc)) from exc

        title = await self._get_canonical_title(identifier)
        if season_id is not None:
            season = await self._catalog.get_season(season_id)
            if season is None or season.title_id != title.id or title.kind != "tv_show":
                raise AppError(404, "not_found", "Season not found.")
        if episode_id is not None:
            context = await self._catalog.get_episode_context(episode_id)
            if context is None or context[2].id != title.id or title.kind != "tv_show":
                raise AppError(404, "not_found", "Episode not found.")

        rows = await self._repo.list_active_availability(
            title_id=title.id,
            region=resolved_region,
            offer_type=offer_type,
            quality=quality,
            season_id=season_id,
            episode_id=episode_id,
            today=utcnow().date(),
        )
        items: list[AvailabilityOfferItem] = []
        for source, provider in rows:
            deep_link = allowed_https_url(
                source.deep_link_url,
                self._settings.streaming_allowed_deep_link_hosts,
            )
            policy = resolve_playback_policy(
                provider_slug=provider.slug,
                integration_type=provider.integration_type,
                provider_watch_party_allowed=provider.watch_party_allowed,
                has_valid_deep_link=deep_link is not None,
                settings=self._settings,
                registry=self._registry,
            )
            if not policy.playable:
                continue
            if policy.mode in {"deep_link", "manual"} and deep_link is None:
                continue
            items.append(
                AvailabilityOfferItem(
                    id=source.id,
                    provider=AvailabilityProviderSummary(
                        id=provider.id,
                        slug=provider.slug,
                        name=provider.name,
                        logo_url=https_url(provider.logo_url),
                        homepage_url=https_url(provider.homepage_url),
                        integration_type=_validate_integration_type(provider.integration_type),
                    ),
                    region=source.region,
                    offer_type=_validate_offer_type(source.offer_type),
                    quality=_validate_quality(source.quality),
                    deep_link_url=deep_link,
                    available_from=source.available_from,
                    available_to=source.available_to,
                    last_verified_at=source.last_verified_at,
                    playback=self._policy_schema(policy),
                )
            )
        return AvailabilityResponse(
            title_id=title.id,
            region=resolved_region,
            items=items,
        )

    async def list_subtitles(
        self,
        identifier: str,
        *,
        episode_id: uuid.UUID | None = None,
    ) -> SubtitleListResponse:
        title = await self._get_canonical_title(identifier)
        if episode_id is not None:
            context = await self._catalog.get_episode_context(episode_id)
            if context is None or context[2].id != title.id or title.kind != "tv_show":
                raise AppError(404, "not_found", "Episode not found.")
        rows = await self._repo.list_subtitles(title_id=title.id, episode_id=episode_id)
        items: list[SubtitleItem] = []
        for row in rows:
            if row.source not in _AUTHORIZED_SUBTITLE_SOURCES:
                continue
            source_url = allowed_https_url(
                row.source_url,
                self._settings.streaming_allowed_subtitle_hosts,
            )
            if source_url is None:
                continue
            if row.format not in _SUBTITLE_FORMATS:
                continue
            items.append(
                SubtitleItem(
                    id=row.id,
                    title_id=row.title_id,
                    episode_id=row.episode_id,
                    language=row.language,
                    label=row.label,
                    format=cast(SubtitleFormat, row.format),
                    source=cast(PublicSubtitleSource, row.source),
                    is_forced=row.is_forced,
                    is_sdh=row.is_sdh,
                )
            )
        return SubtitleListResponse(title_id=title.id, items=items)

    async def ensure_provider(
        self,
        *,
        slug: str,
        name: str,
        integration_type: str = "deep_link",
        logo_url: str | None = None,
        homepage_url: str | None = None,
        watch_party_allowed: bool = False,
        is_active: bool = True,
    ) -> StreamingProvider:
        clean_slug = slug.strip().lower()
        if len(clean_slug) > _MAX_PROVIDER_SLUG_LENGTH or not _SLUG_RE.fullmatch(clean_slug):
            raise ValueError("Provider slug must be lowercase kebab-case within 60 characters.")
        clean_name = name.strip()
        if not clean_name or len(clean_name) > _MAX_PROVIDER_NAME_LENGTH:
            raise ValueError("Provider name must be 1-120 characters.")
        valid_type = _validate_integration_type(integration_type)
        safe_logo = _validate_optional_https_url(logo_url, "logo_url")
        safe_homepage = _validate_optional_https_url(homepage_url, "homepage_url")

        existing = await self._repo.get_provider_by_slug(clean_slug)
        if existing is None:
            row = StreamingProvider(
                slug=clean_slug,
                name=clean_name,
                logo_url=safe_logo,
                homepage_url=safe_homepage,
                integration_type=valid_type,
                watch_party_allowed=bool(watch_party_allowed),
                is_active=bool(is_active),
            )
            self._repo.session.add(row)
            await self._repo.session.flush()
            return row
        existing.name = clean_name
        existing.integration_type = valid_type
        existing.watch_party_allowed = bool(watch_party_allowed)
        existing.is_active = bool(is_active)
        if safe_logo is not None:
            existing.logo_url = safe_logo
        if safe_homepage is not None:
            existing.homepage_url = safe_homepage
        await self._repo.session.flush()
        return existing

    async def add_source(
        self,
        *,
        provider: StreamingProvider,
        title: Title,
        region: str,
        offer_type: str,
        quality: str,
        deep_link_url: str,
        season_id: uuid.UUID | None = None,
        episode_id: uuid.UUID | None = None,
        available_from: date | None = None,
        available_to: date | None = None,
        is_active: bool = True,
    ) -> StreamingSource:
        if not provider.is_active:
            raise ValueError("Streaming provider is not active.")
        if title.deleted_at is not None:
            raise ValueError("Cannot attach streaming availability to a deleted title.")
        valid_integration = _validate_integration_type(provider.integration_type)
        if valid_integration == "partner_api":
            adapter = self._registry.get(provider.slug)
            if adapter is None or not adapter.is_configured(self._settings):
                raise ValueError("Partner API providers require a registered, configured adapter.")
        elif valid_integration not in {"deep_link", "manual"}:
            raise ValueError("Only deep_link or manual providers accept streaming sources here.")
        clean_region = _normalize_region(region)
        valid_offer_type = _validate_offer_type(offer_type)
        valid_quality = _validate_quality(quality)
        safe_link = allowed_https_url(
            deep_link_url,
            self._settings.streaming_allowed_deep_link_hosts,
        )
        if safe_link is None:
            raise ValueError("Streaming source deep link must be an HTTPS URL on an allowed host.")
        if (
            available_from is not None
            and available_to is not None
            and available_to < available_from
        ):
            raise ValueError("available_to must not be earlier than available_from.")
        if season_id is not None and episode_id is not None:
            raise ValueError("A streaming source targets a season or an episode, not both.")
        if season_id is not None:
            season = await self._catalog.get_season(season_id)
            if season is None or season.title_id != title.id or title.kind != "tv_show":
                raise ValueError("Season does not belong to a TV title.")
        if episode_id is not None:
            context = await self._catalog.get_episode_context(episode_id)
            if context is None or context[2].id != title.id or title.kind != "tv_show":
                raise ValueError("Episode does not belong to a TV title.")

        now = utcnow()
        existing = await self._repo.find_source(
            provider_id=provider.id,
            title_id=title.id,
            season_id=season_id,
            episode_id=episode_id,
            region=clean_region,
            offer_type=valid_offer_type,
            quality=valid_quality,
        )
        if existing is None:
            row = StreamingSource(
                provider_id=provider.id,
                title_id=title.id,
                season_id=season_id,
                episode_id=episode_id,
                region=clean_region,
                offer_type=valid_offer_type,
                quality=valid_quality,
                deep_link_url=safe_link,
                available_from=available_from,
                available_to=available_to,
                last_verified_at=now,
                is_active=bool(is_active),
            )
            self._repo.session.add(row)
            await self._repo.session.flush()
            return row
        existing.deep_link_url = safe_link
        existing.available_from = available_from
        existing.available_to = available_to
        existing.last_verified_at = now
        existing.is_active = bool(is_active)
        await self._repo.session.flush()
        return existing

    async def create_subtitle(
        self,
        *,
        title: Title,
        source: str,
        source_url: str,
        language: str,
        label: str,
        format: str,
        episode_id: uuid.UUID | None = None,
        is_forced: bool = False,
        is_sdh: bool = False,
        uploaded_by_user_id: uuid.UUID | None = None,
    ) -> Subtitle:
        if title.deleted_at is not None:
            raise ValueError("Cannot attach subtitles to a deleted title.")
        if source not in _SUBTITLE_SOURCES:
            raise ValueError(f"Unsupported subtitle source: {source!r}")
        if format not in _SUBTITLE_FORMATS:
            raise ValueError(f"Unsupported subtitle format: {format!r}")
        clean_language = language.strip()
        if (
            not clean_language
            or len(clean_language) > _MAX_SUBTITLE_LANGUAGE_LENGTH
            or not _LANGUAGE_RE.fullmatch(clean_language)
        ):
            raise ValueError("Subtitle language must be a BCP-47 tag within 10 characters.")
        clean_label = label.strip()
        if not clean_label or len(clean_label) > _MAX_SUBTITLE_LABEL_LENGTH:
            raise ValueError("Subtitle label must be 1-120 characters.")
        if source == "user":
            if uploaded_by_user_id is None:
                raise ValueError("User-submitted subtitles require an uploader.")
            safe_url = https_url(source_url)
            if safe_url is None:
                raise ValueError("Subtitle source URL must be a clean HTTPS URL.")
        else:
            safe_url = allowed_https_url(
                source_url,
                self._settings.streaming_allowed_subtitle_hosts,
            )
            if safe_url is None:
                raise ValueError(
                    "Licensed/provider subtitle URLs must be HTTPS on an allowed host."
                )
        if episode_id is not None:
            context = await self._catalog.get_episode_context(episode_id)
            if context is None or context[2].id != title.id or title.kind != "tv_show":
                raise ValueError("Subtitle episode does not belong to a TV title.")

        existing = await self._repo.find_subtitle(
            title_id=title.id,
            episode_id=episode_id,
            language=clean_language,
            label=clean_label,
            source_url=safe_url,
        )
        if existing is None:
            row = Subtitle(
                title_id=title.id,
                episode_id=episode_id,
                language=clean_language,
                label=clean_label,
                format=format,
                source_url=safe_url,
                is_forced=bool(is_forced),
                is_sdh=bool(is_sdh),
                source=source,
                uploaded_by_user_id=uploaded_by_user_id,
            )
            self._repo.session.add(row)
            await self._repo.session.flush()
            return row
        existing.format = format
        existing.is_forced = bool(is_forced)
        existing.is_sdh = bool(is_sdh)
        existing.source = source
        existing.uploaded_by_user_id = uploaded_by_user_id
        await self._repo.session.flush()
        return existing

    @staticmethod
    def _policy_schema(policy: PlaybackPolicy) -> PlaybackPolicySchema:
        return PlaybackPolicySchema(
            mode=policy.mode,
            playable=policy.playable,
            embed_allowed=policy.embed_allowed,
            watch_party_allowed=policy.watch_party_allowed,
            session_required=policy.session_required,
        )


__all__ = ["StreamingService"]
