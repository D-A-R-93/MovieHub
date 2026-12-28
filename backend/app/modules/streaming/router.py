from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response

from app.modules.streaming.dependencies import StreamingServiceDep
from app.modules.streaming.schemas import AvailabilityResponse, SubtitleListResponse

router = APIRouter(tags=["streaming"])

_CACHE_CONTROL = "public, max-age=60"

RegionQuery = Annotated[
    str | None,
    Query(
        min_length=2,
        max_length=2,
        pattern=r"^[A-Z]{2}$",
        description="ISO 3166-1 alpha-2 region code (defaults to the configured region).",
    ),
]
OfferTypeQuery = Annotated[
    Literal["flatrate", "rent", "buy", "free", "ads"] | None,
    Query(description="Filter by offer type."),
]
QualityQuery = Annotated[
    Literal["sd", "hd", "uhd", "unknown"] | None,
    Query(description="Filter by maximum quality."),
]
SeasonIdQuery = Annotated[
    uuid.UUID | None,
    Query(description="Optional TV season target; includes title-level availability."),
]
EpisodeIdQuery = Annotated[
    uuid.UUID | None,
    Query(description="Optional TV episode target; includes title-level availability."),
]


def _set_cache_headers(response: Response) -> None:
    response.headers["Cache-Control"] = _CACHE_CONTROL


@router.get(
    "/titles/{identifier}/availability",
    response_model=AvailabilityResponse,
    description=(
        "Where-to-watch availability for a title by region. Only active, authorized, "
        "policy-permitted offers with validated HTTPS deep links are returned; MovieHub "
        "does not host, proxy, or stream video."
    ),
)
async def get_title_availability(
    identifier: str,
    response: Response,
    service: StreamingServiceDep,
    region: RegionQuery = None,
    offer_type: OfferTypeQuery = None,
    quality: QualityQuery = None,
    season_id: SeasonIdQuery = None,
    episode_id: EpisodeIdQuery = None,
) -> AvailabilityResponse:
    payload = await service.list_availability(
        identifier,
        region=region,
        offer_type=offer_type,
        quality=quality,
        season_id=season_id,
        episode_id=episode_id,
    )
    _set_cache_headers(response)
    return payload


@router.get(
    "/titles/{identifier}/subtitles",
    response_model=SubtitleListResponse,
    description=(
        "Subtitle metadata for a title from provider or licensed sources only. "
        "URLs are returned only when their host is on the server-side allowlist."
    ),
)
async def list_title_subtitles(
    identifier: str,
    response: Response,
    service: StreamingServiceDep,
    episode_id: EpisodeIdQuery = None,
) -> SubtitleListResponse:
    payload = await service.list_subtitles(identifier, episode_id=episode_id)
    _set_cache_headers(response)
    return payload
