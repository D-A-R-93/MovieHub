from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.core.config import Settings
from app.integrations.streaming import (
    PartnerAdapterRegistry,
    PartnerPlaybackSession,
    PlaybackNotAllowedError,
)

IntegrationType = Literal["deep_link", "partner_api", "manual"]


@dataclass(frozen=True)
class PlaybackPolicy:
    mode: IntegrationType
    playable: bool
    embed_allowed: bool
    watch_party_allowed: bool
    session_required: bool


def _watch_party_permitted(
    *,
    provider_slug: str,
    provider_watch_party_allowed: bool,
    settings: Settings,
) -> bool:
    """Default deny: both the database policy flag and the server-side
    agreement allowlist must permit shared viewing."""

    return bool(
        provider_watch_party_allowed
        and provider_slug in settings.streaming_watch_party_allowed_slugs
    )


def resolve_playback_policy(
    *,
    provider_slug: str,
    integration_type: str,
    provider_watch_party_allowed: bool,
    has_valid_deep_link: bool,
    settings: Settings,
    registry: PartnerAdapterRegistry,
) -> PlaybackPolicy:
    """Compute the effective playback policy for a provider.

    * ``deep_link`` / ``manual`` providers are playable only when a validated
      deep link exists, are never embedded, and are never hosted or proxied.
    * ``partner_api`` providers are playable only when a registered partner
      adapter is configured with server-side credentials.
    * Watch Party stays denied unless the provider row opts in *and* the
      server-side agreement allowlist includes the slug (and, for partner
      adapters, the adapter enables it).
    """

    if integration_type == "partner_api":
        adapter = registry.get(provider_slug)
        configured = adapter is not None and adapter.is_configured(settings)
        permitted_watch_party = _watch_party_permitted(
            provider_slug=provider_slug,
            provider_watch_party_allowed=provider_watch_party_allowed,
            settings=settings,
        )
        return PlaybackPolicy(
            mode="partner_api",
            playable=configured,
            embed_allowed=bool(configured and adapter is not None and adapter.embed_enabled),
            watch_party_allowed=bool(
                configured
                and adapter is not None
                and adapter.watch_party_enabled
                and permitted_watch_party
            ),
            session_required=bool(configured and adapter is not None and adapter.session_required),
        )

    if integration_type in {"deep_link", "manual"}:
        return PlaybackPolicy(
            mode="deep_link" if integration_type == "deep_link" else "manual",
            playable=has_valid_deep_link,
            embed_allowed=False,
            watch_party_allowed=_watch_party_permitted(
                provider_slug=provider_slug,
                provider_watch_party_allowed=provider_watch_party_allowed,
                settings=settings,
            ),
            session_required=False,
        )

    # Unknown integration types fail closed.
    return PlaybackPolicy(
        mode="deep_link",
        playable=False,
        embed_allowed=False,
        watch_party_allowed=False,
        session_required=False,
    )


def create_partner_playback_session(
    *,
    provider_slug: str,
    integration_type: str,
    settings: Settings,
    registry: PartnerAdapterRegistry,
    title_id: object,
    source_id: object,
    user_id: object,
) -> PartnerPlaybackSession:
    """Mint a partner playback session server-side, or fail closed.

    Sessions are created on demand and must be sent with ``Cache-Control:
    no-store`` by any future endpoint; they are never persisted in Redis or
    other shared caches.
    """

    adapter = registry.get(provider_slug) if integration_type == "partner_api" else None
    if adapter is None or not adapter.is_configured(settings):
        raise PlaybackNotAllowedError("Playback sessions are not enabled for this provider.")
    return adapter.create_session(
        settings=settings,
        title_id=title_id,
        source_id=source_id,
        user_id=user_id,
    )


__all__ = [
    "IntegrationType",
    "PlaybackPolicy",
    "create_partner_playback_session",
    "resolve_playback_policy",
]
