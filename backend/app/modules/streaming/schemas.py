from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

OfferType = Literal["flatrate", "rent", "buy", "free", "ads"]
AvailabilityQuality = Literal["sd", "hd", "uhd", "unknown"]
IntegrationType = Literal["deep_link", "partner_api", "manual"]
SubtitleFormat = Literal["vtt", "srt"]
PublicSubtitleSource = Literal["provider", "licensed"]


class StreamingSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AvailabilityProviderSummary(StreamingSchema):
    id: uuid.UUID
    slug: str
    name: str
    logo_url: str | None
    homepage_url: str | None
    integration_type: IntegrationType


class PlaybackPolicySchema(StreamingSchema):
    mode: IntegrationType
    playable: bool
    embed_allowed: bool
    watch_party_allowed: bool
    session_required: bool


class AvailabilityOfferItem(StreamingSchema):
    id: uuid.UUID
    provider: AvailabilityProviderSummary
    region: str
    offer_type: OfferType
    quality: AvailabilityQuality
    deep_link_url: str | None
    available_from: date | None
    available_to: date | None
    last_verified_at: datetime | None
    playback: PlaybackPolicySchema


class AvailabilityResponse(StreamingSchema):
    title_id: uuid.UUID
    region: str
    items: list[AvailabilityOfferItem]


class SubtitleItem(StreamingSchema):
    id: uuid.UUID
    title_id: uuid.UUID
    episode_id: uuid.UUID | None
    language: str
    label: str
    format: SubtitleFormat
    source: PublicSubtitleSource
    is_forced: bool
    is_sdh: bool


class SubtitleListResponse(StreamingSchema):
    title_id: uuid.UUID
    items: list[SubtitleItem]


__all__ = [
    "AvailabilityOfferItem",
    "AvailabilityProviderSummary",
    "AvailabilityQuality",
    "AvailabilityResponse",
    "IntegrationType",
    "OfferType",
    "PlaybackPolicySchema",
    "PublicSubtitleSource",
    "StreamingSchema",
    "SubtitleFormat",
    "SubtitleItem",
    "SubtitleListResponse",
]
