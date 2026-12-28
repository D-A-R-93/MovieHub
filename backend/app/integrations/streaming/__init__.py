from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from app.core.config import Settings


class PlaybackNotAllowedError(Exception):
    """Raised when a playback/session capability is not permitted or configured."""

    code = "playback_not_allowed"


@dataclass(frozen=True)
class PartnerPlaybackSession:
    provider_slug: str
    session_token: str
    expires_at: datetime


class PartnerPlaybackAdapter(Protocol):
    """Server-side contract for an authorized partner streaming integration.

    Adapters read credentials from server-side settings only. No partner
    adapter ships in Phase 6, so every ``partner_api`` provider is disabled
    until an adapter is registered and its credentials are configured.
    """

    slug: str
    embed_enabled: bool
    watch_party_enabled: bool
    session_required: bool

    def is_configured(self, settings: Settings) -> bool: ...

    def create_session(
        self,
        *,
        settings: Settings,
        title_id: object,
        source_id: object,
        user_id: object,
    ) -> PartnerPlaybackSession: ...


class PartnerAdapterRegistry:
    def __init__(self) -> None:
        self._adapters: dict[str, PartnerPlaybackAdapter] = {}

    def register(self, adapter: PartnerPlaybackAdapter) -> None:
        slug = adapter.slug.strip().lower()
        if not slug:
            raise ValueError("Partner adapter slug must not be empty.")
        self._adapters[slug] = adapter

    def get(self, slug: str) -> PartnerPlaybackAdapter | None:
        return self._adapters.get(slug.strip().lower())

    def clear(self) -> None:
        self._adapters.clear()


_default_registry = PartnerAdapterRegistry()


def get_default_partner_registry() -> PartnerAdapterRegistry:
    return _default_registry


__all__ = [
    "PartnerAdapterRegistry",
    "PartnerPlaybackAdapter",
    "PartnerPlaybackSession",
    "PlaybackNotAllowedError",
    "get_default_partner_registry",
]
