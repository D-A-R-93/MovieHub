from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Literal, cast

from app.integrations.provider import (
    AvailabilityQuality,
    MediaType,
    OfferType,
    ProviderAvailability,
    ProviderAvailabilityOffer,
    ProviderCredit,
    ProviderEpisode,
    ProviderGenre,
    ProviderPayloadError,
    ProviderSeason,
    ProviderSeasonRef,
    ProviderTextTranslation,
    ProviderTitle,
    ProviderTitleTranslation,
    ProviderVideo,
)

_NUMERIC_ID = re.compile(r"^[0-9]+$")
_IMDB_ID = re.compile(r"^tt[0-9]{5,}$")
_YOUTUBE_KEY = re.compile(r"^[A-Za-z0-9_-]{6,64}$")
_ISO_LANGUAGE = re.compile(r"^[a-z]{2,3}$")

_MOVIE_STATUS_MAP = {
    "rumored": "announced",
    "planned": "announced",
    "in production": "in_production",
    "post production": "post_production",
    "released": "released",
    "canceled": "canceled",
    "cancelled": "canceled",
}
_TV_STATUS_MAP = {
    "returning series": "returning_series",
    "planned": "announced",
    "in production": "in_production",
    "pilot": "in_production",
    "ended": "ended",
    "canceled": "canceled",
    "cancelled": "canceled",
}

_ALLOWED_VIDEO_TYPES = frozenset({"trailer", "teaser", "clip", "featurette"})
_SYNC_CREW_JOBS = frozenset(
    {
        "director",
        "creator",
        "writer",
        "screenplay",
        "story",
        "producer",
        "executive producer",
        "director of photography",
        "original music composer",
        "editor",
    }
)
_PREFERRED_REGIONS = {"fa": "IR", "en": "US"}
_MAX_OVERVIEW_LENGTH = 5000


def map_movie_status(status: object) -> str:
    if isinstance(status, str):
        mapped = _MOVIE_STATUS_MAP.get(status.strip().lower())
        if mapped is not None:
            return mapped
    return "announced"


def map_tv_status(status: object) -> str:
    if isinstance(status, str):
        mapped = _TV_STATUS_MAP.get(status.strip().lower())
        if mapped is not None:
            return mapped
    return "announced"


def _payload_mapping(value: object, what: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ProviderPayloadError(f"TMDB {what} must be an object.")
    return cast(Mapping[str, Any], value)


def _payload_list(value: object, what: str) -> list[object]:
    if not isinstance(value, list):
        raise ProviderPayloadError(f"TMDB {what} must be a list.")
    return cast(list[object], value)


def _clean_text(value: object, *, max_length: int) -> str | None:
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    if not stripped:
        return None
    return stripped[:max_length]


def _clean_overview(value: object) -> str | None:
    return _clean_text(value, max_length=_MAX_OVERVIEW_LENGTH)


def _numeric_id(value: object) -> str:
    if isinstance(value, bool):
        raise ProviderPayloadError("TMDB identifier must be numeric.")
    if isinstance(value, int):
        value = str(value)
    if not isinstance(value, str) or not _NUMERIC_ID.fullmatch(value.strip()):
        raise ProviderPayloadError("TMDB identifier must be numeric.")
    return value.strip()


def _optional_nonnegative_int(value: object) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        number = value
    elif isinstance(value, float):
        if not value.is_integer():
            return None
        number = int(value)
    elif isinstance(value, str):
        try:
            number = int(value)
        except ValueError:
            return None
    else:
        return None
    return number if number >= 0 else None


def _optional_positive_int(value: object) -> int | None:
    number = _optional_nonnegative_int(value)
    return number if number and number > 0 else None


def _decimal(value: object, *, default: Decimal = Decimal("0")) -> Decimal:
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        raise ProviderPayloadError("TMDB numeric field is invalid.")
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ProviderPayloadError("TMDB numeric field is invalid.") from None
    if not parsed.is_finite():
        raise ProviderPayloadError("TMDB numeric field is invalid.")
    return parsed


def _parse_date(value: object) -> date | None:
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    if len(stripped) < 10:
        return None
    try:
        return date.fromisoformat(stripped[:10])
    except ValueError:
        return None


def _parse_datetime(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    if not stripped:
        return None
    candidate = stripped.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def image_url(image_base_url: str, path: object, size: str) -> str | None:
    if not isinstance(path, str):
        return None
    cleaned = path.strip()
    if (
        not cleaned
        or not cleaned.startswith("/")
        or "//" in cleaned
        or ".." in cleaned
        or any(character.isspace() for character in cleaned)
    ):
        return None
    return f"{image_base_url.rstrip('/')}/{size}{cleaned}"


def _parse_translations(
    payload: Mapping[str, Any],
    *,
    kind: Literal["title", "season"],
) -> list[ProviderTitleTranslation | ProviderTextTranslation]:
    translations_block = _payload_mapping(payload.get("translations", {}), "translations")
    entries = _payload_list(translations_block.get("translations", []), "translations list")
    grouped: dict[str, list[tuple[str, Mapping[str, Any]]]] = {}
    for entry in entries:
        entry_mapping = _payload_mapping(entry, "translation entry")
        locale = entry_mapping.get("iso_639_1")
        if not isinstance(locale, str):
            continue
        normalized_locale = locale.strip().lower()
        if not _ISO_LANGUAGE.fullmatch(normalized_locale):
            continue
        if normalized_locale not in _wanted_locales(payload):
            continue
        region = entry_mapping.get("iso_3166_1")
        region_code = region.strip().upper() if isinstance(region, str) else ""
        grouped.setdefault(normalized_locale, []).append(
            (region_code, _payload_mapping(entry_mapping.get("data", {}), "translation data"))
        )

    results: list[ProviderTitleTranslation | ProviderTextTranslation] = []
    for locale, candidates in grouped.items():
        preferred = _PREFERRED_REGIONS.get(locale)
        selected = next(
            (data for region, data in candidates if preferred and region == preferred),
            candidates[0][1],
        )
        if kind == "title":
            title = _clean_text(selected.get("title") or selected.get("name"), max_length=500)
            if title is None:
                continue
            results.append(
                ProviderTitleTranslation(
                    locale=locale,
                    title=title,
                    overview=_clean_overview(selected.get("overview")),
                    tagline=_clean_text(selected.get("tagline"), max_length=500),
                )
            )
        else:
            name = _clean_text(selected.get("title") or selected.get("name"), max_length=300)
            if name is None:
                continue
            results.append(
                ProviderTextTranslation(
                    locale=locale,
                    text=name,
                    overview=_clean_overview(selected.get("overview")),
                )
            )
    return results


def _wanted_locales(payload: Mapping[str, Any]) -> set[str]:
    locales = {"fa", "en"}
    original = payload.get("original_language")
    if isinstance(original, str) and _ISO_LANGUAGE.fullmatch(original.strip().lower()):
        locales.add(original.strip().lower())
    return locales


def _parse_genres(payload: Mapping[str, Any], media_type: MediaType) -> tuple[ProviderGenre, ...]:
    raw_genres = payload.get("genres", [])
    if raw_genres is None:
        return ()
    genres: list[ProviderGenre] = []
    seen: set[str] = set()
    for item in _payload_list(raw_genres, "genres"):
        mapping = _payload_mapping(item, "genre")
        external_id = _numeric_id(mapping.get("id"))
        if external_id in seen:
            continue
        seen.add(external_id)
        name = _clean_text(mapping.get("name"), max_length=120) or f"Genre {external_id}"
        genres.append(ProviderGenre(external_id=external_id, name=name))
    return tuple(genres)


def _person_url(image_base_url: str, profile_path: object) -> str | None:
    return image_url(image_base_url, profile_path, "w185")


def _parse_credits(
    payload: Mapping[str, Any],
    *,
    media_type: MediaType,
    image_base_url: str,
) -> tuple[ProviderCredit, ...]:
    credits_block = _payload_mapping(payload.get("credits", {}), "credits")
    credits: list[ProviderCredit] = []
    seen_keys: set[tuple[str, str, str, str]] = set()

    for item in _payload_list(credits_block.get("cast", []), "cast"):
        mapping = _payload_mapping(item, "cast member")
        person_id = _numeric_id(mapping.get("id"))
        name = _clean_text(mapping.get("name"), max_length=300)
        if name is None:
            raise ProviderPayloadError("TMDB cast member is missing a name.")
        character = _clean_text(mapping.get("character"), max_length=300)
        order = _optional_nonnegative_int(mapping.get("order"))
        key = (person_id, "cast", "", character or "")
        if key in seen_keys:
            continue
        seen_keys.add(key)
        credits.append(
            ProviderCredit(
                person_external_id=person_id,
                name=name,
                known_for_department=_clean_text(
                    mapping.get("known_for_department"), max_length=32
                ),
                profile_url=_person_url(image_base_url, mapping.get("profile_path")),
                popularity=max(Decimal("0"), _decimal(mapping.get("popularity"))),
                credit_type="cast",
                character_name=character,
                job=None,
                department=None,
                billing_order=order if order is not None else len(credits),
            )
        )

    for item in _payload_list(credits_block.get("crew", []), "crew"):
        mapping = _payload_mapping(item, "crew member")
        job = _clean_text(mapping.get("job"), max_length=100)
        if job is None or job.lower() not in _SYNC_CREW_JOBS:
            continue
        person_id = _numeric_id(mapping.get("id"))
        name = _clean_text(mapping.get("name"), max_length=300)
        if name is None:
            raise ProviderPayloadError("TMDB crew member is missing a name.")
        key = (person_id, "crew", job.lower(), "")
        if key in seen_keys:
            continue
        seen_keys.add(key)
        credits.append(
            ProviderCredit(
                person_external_id=person_id,
                name=name,
                known_for_department=_clean_text(
                    mapping.get("known_for_department") or mapping.get("department"),
                    max_length=32,
                ),
                profile_url=_person_url(image_base_url, mapping.get("profile_path")),
                popularity=max(Decimal("0"), _decimal(mapping.get("popularity"))),
                credit_type="crew",
                character_name=None,
                job=job,
                department=_clean_text(mapping.get("department"), max_length=100),
                billing_order=None,
            )
        )

    if media_type == "tv_show":
        for item in _payload_list(payload.get("created_by", []), "created_by"):
            mapping = _payload_mapping(item, "creator")
            person_id = _numeric_id(mapping.get("id"))
            name = _clean_text(mapping.get("name"), max_length=300)
            if name is None:
                raise ProviderPayloadError("TMDB creator is missing a name.")
            key = (person_id, "crew", "creator", "")
            if key in seen_keys:
                continue
            seen_keys.add(key)
            credits.append(
                ProviderCredit(
                    person_external_id=person_id,
                    name=name,
                    known_for_department="Production",
                    profile_url=_person_url(image_base_url, mapping.get("profile_path")),
                    popularity=Decimal("0"),
                    credit_type="crew",
                    character_name=None,
                    job="Creator",
                    department="Production",
                    billing_order=None,
                )
            )
    return tuple(credits)


def _parse_videos(payload: Mapping[str, Any]) -> tuple[ProviderVideo, ...]:
    videos_block = _payload_mapping(payload.get("videos", {}), "videos")
    results: list[ProviderVideo] = []
    seen_keys: set[str] = set()
    for item in _payload_list(videos_block.get("results", []), "video list"):
        mapping = _payload_mapping(item, "video")
        if mapping.get("site") != "YouTube":
            continue
        if mapping.get("official") is not True:
            continue
        key = mapping.get("key")
        if not isinstance(key, str) or not _YOUTUBE_KEY.fullmatch(key.strip()):
            continue
        cleaned_key = key.strip()
        if cleaned_key in seen_keys:
            continue
        seen_keys.add(cleaned_key)
        raw_type = mapping.get("type")
        normalized_type = raw_type.strip().lower() if isinstance(raw_type, str) else "other"
        video_type = normalized_type if normalized_type in _ALLOWED_VIDEO_TYPES else "other"
        raw_language = mapping.get("iso_639_1")
        language: str | None = None
        if isinstance(raw_language, str):
            candidate_language = raw_language.strip().lower()
            if _ISO_LANGUAGE.fullmatch(candidate_language):
                language = candidate_language
        results.append(
            ProviderVideo(
                provider="youtube",
                external_video_id=cleaned_key,
                video_type=video_type,
                name=_clean_text(mapping.get("name"), max_length=300),
                language=language,
                is_official=True,
                published_at=_parse_datetime(mapping.get("published_at")),
                thumbnail_url=None,
            )
        )
    return tuple(results)


def _parse_imdb_id(payload: Mapping[str, Any]) -> str | None:
    external_ids = payload.get("external_ids")
    if not isinstance(external_ids, Mapping):
        return None
    imdb_id = external_ids.get("imdb_id")
    if not isinstance(imdb_id, str):
        return None
    cleaned = imdb_id.strip()
    if not _IMDB_ID.fullmatch(cleaned) or len(cleaned) > 191:
        return None
    return cleaned


def _parse_season_refs(
    payload: Mapping[str, Any],
    image_base_url: str,
) -> tuple[ProviderSeasonRef, ...]:
    raw_seasons = payload.get("seasons", [])
    if raw_seasons is None:
        return ()
    refs: list[ProviderSeasonRef] = []
    seen_numbers: set[int] = set()
    for item in _payload_list(raw_seasons, "seasons"):
        mapping = _payload_mapping(item, "season summary")
        season_number = _optional_nonnegative_int(mapping.get("season_number"))
        if season_number is None or season_number in seen_numbers:
            continue
        seen_numbers.add(season_number)
        refs.append(
            ProviderSeasonRef(
                season_number=season_number,
                name=_clean_text(mapping.get("name"), max_length=300) or f"Season {season_number}",
                overview=_clean_overview(mapping.get("overview")),
                air_date=_parse_date(mapping.get("air_date")),
                episode_count=_optional_nonnegative_int(mapping.get("episode_count")),
                poster_url=image_url(image_base_url, mapping.get("poster_path"), "w500"),
            )
        )
    return tuple(refs)


def parse_title_payload(
    payload: Mapping[str, Any],
    *,
    media_type: MediaType,
    image_base_url: str,
) -> ProviderTitle:
    external_id = _numeric_id(payload.get("id"))
    if media_type == "movie":
        source_title = _clean_text(
            payload.get("original_title") or payload.get("title"), max_length=500
        )
        status = map_movie_status(payload.get("status"))
        first_release_date = _parse_date(payload.get("release_date"))
    else:
        source_title = _clean_text(
            payload.get("original_name") or payload.get("name"), max_length=500
        )
        status = map_tv_status(payload.get("status"))
        first_release_date = _parse_date(payload.get("first_air_date"))
    if source_title is None:
        raise ProviderPayloadError("TMDB title payload is missing a title.")

    original_language = _clean_text(payload.get("original_language"), max_length=10)
    if original_language is None:
        original_language = "und"
    original_language = original_language.lower()

    popularity = max(Decimal("0"), _decimal(payload.get("popularity"))).quantize(Decimal("0.001"))
    vote_average = min(Decimal("10"), max(Decimal("0"), _decimal(payload.get("vote_average"))))
    vote_average = vote_average.quantize(Decimal("0.1"))
    vote_count = _optional_nonnegative_int(payload.get("vote_count")) or 0
    translations = cast(
        list[ProviderTitleTranslation],
        _parse_translations(payload, kind="title"),
    )

    runtime_minutes: int | None = None
    budget: int | None = None
    revenue: int | None = None
    last_air_date: date | None = None
    number_of_seasons: int | None = None
    number_of_episodes: int | None = None
    in_production = False
    seasons: tuple[ProviderSeasonRef, ...] = ()
    if media_type == "movie":
        runtime_minutes = _optional_positive_int(payload.get("runtime"))
        raw_budget = _optional_nonnegative_int(payload.get("budget"))
        raw_revenue = _optional_nonnegative_int(payload.get("revenue"))
        budget = raw_budget if raw_budget else None
        revenue = raw_revenue if raw_revenue else None
    else:
        last_air_date = _parse_date(payload.get("last_air_date"))
        number_of_seasons = _optional_nonnegative_int(payload.get("number_of_seasons"))
        number_of_episodes = _optional_nonnegative_int(payload.get("number_of_episodes"))
        in_production = payload.get("in_production") is True
        seasons = _parse_season_refs(payload, image_base_url)

    return ProviderTitle(
        media_type=media_type,
        external_id=external_id,
        original_title=source_title,
        original_language=original_language,
        status=status,
        first_release_date=first_release_date,
        popularity=popularity,
        vote_average=vote_average,
        vote_count=vote_count,
        poster_url=image_url(image_base_url, payload.get("poster_path"), "w500"),
        backdrop_url=image_url(image_base_url, payload.get("backdrop_path"), "w780"),
        translations=tuple(translations),
        genres=_parse_genres(payload, media_type),
        credits=_parse_credits(payload, media_type=media_type, image_base_url=image_base_url),
        videos=_parse_videos(payload),
        imdb_id=_parse_imdb_id(payload),
        runtime_minutes=runtime_minutes,
        budget=budget,
        revenue=revenue,
        last_air_date=last_air_date,
        number_of_seasons=number_of_seasons,
        number_of_episodes=number_of_episodes,
        in_production=in_production,
        seasons=seasons,
    )


def parse_list_payload(
    payload: Mapping[str, Any],
    *,
    media_type: MediaType,
) -> tuple[tuple[str, ...], int]:
    total_pages = _optional_positive_int(payload.get("total_pages")) or 1
    items: list[str] = []
    for item in _payload_list(payload.get("results"), "list results"):
        mapping = _payload_mapping(item, "list item")
        items.append(_numeric_id(mapping.get("id")))
    return tuple(items), total_pages


def _parse_episodes(
    payload: Mapping[str, Any],
    *,
    image_base_url: str,
    fa_payload: Mapping[str, Any] | None,
) -> tuple[ProviderEpisode, ...]:
    fa_episodes: dict[int, Mapping[str, Any]] = {}
    if fa_payload is not None:
        for item in _payload_list(fa_payload.get("episodes", []), "episodes"):
            mapping = _payload_mapping(item, "episode")
            number = _optional_nonnegative_int(mapping.get("episode_number"))
            if number is not None:
                fa_episodes[number] = mapping

    episodes: list[ProviderEpisode] = []
    seen_numbers: set[int] = set()
    for item in _payload_list(payload.get("episodes", []), "episodes"):
        mapping = _payload_mapping(item, "episode")
        number = _optional_nonnegative_int(mapping.get("episode_number"))
        if number is None or number < 1 or number in seen_numbers:
            continue
        seen_numbers.add(number)
        name_en = _clean_text(mapping.get("name"), max_length=300) or f"Episode {number}"
        overview_en = _clean_overview(mapping.get("overview"))
        translations: list[ProviderTextTranslation] = [
            ProviderTextTranslation(locale="en", text=name_en, overview=overview_en)
        ]
        fa_mapping = fa_episodes.get(number)
        if fa_mapping is not None:
            name_fa = _clean_text(fa_mapping.get("name"), max_length=300) or name_en
            translations.append(
                ProviderTextTranslation(
                    locale="fa",
                    text=name_fa,
                    overview=_clean_overview(fa_mapping.get("overview")) or overview_en,
                )
            )
        episodes.append(
            ProviderEpisode(
                episode_number=number,
                translations=tuple(translations),
                air_date=_parse_date(mapping.get("air_date")),
                runtime_minutes=_optional_positive_int(mapping.get("runtime")),
                still_url=image_url(image_base_url, mapping.get("still_path"), "w300"),
            )
        )
    return tuple(episodes)


def parse_season_payload(
    payload: Mapping[str, Any],
    *,
    image_base_url: str,
    fa_payload: Mapping[str, Any] | None = None,
) -> ProviderSeason:
    season_number = _optional_nonnegative_int(payload.get("season_number"))
    if season_number is None:
        raise ProviderPayloadError("TMDB season payload is missing a season number.")
    name = _clean_text(payload.get("name"), max_length=300) or f"Season {season_number}"
    overview = _clean_overview(payload.get("overview"))
    translations = cast(
        list[ProviderTextTranslation],
        _parse_translations(payload, kind="season"),
    )
    translation_locales = {translation.locale for translation in translations}
    if "en" not in translation_locales:
        translations.append(ProviderTextTranslation(locale="en", text=name, overview=overview))
    if "fa" not in translation_locales and fa_payload is not None:
        fa_name = _clean_text(fa_payload.get("name"), max_length=300) or name
        translations.append(
            ProviderTextTranslation(
                locale="fa",
                text=fa_name,
                overview=_clean_overview(fa_payload.get("overview")) or overview,
            )
        )
    episodes = _parse_episodes(payload, image_base_url=image_base_url, fa_payload=fa_payload)
    return ProviderSeason(
        season_number=season_number,
        name=name,
        overview=overview,
        air_date=_parse_date(payload.get("air_date")),
        episode_count=(
            _optional_nonnegative_int(payload.get("episode_count"))
            if payload.get("episode_count") is not None
            else len(episodes)
        ),
        poster_url=image_url(image_base_url, payload.get("poster_path"), "w500"),
        translations=tuple(translations),
        episodes=episodes,
    )


_OFFER_TYPE_KEYS: tuple[tuple[str, OfferType], ...] = (
    ("flatrate", "flatrate"),
    ("rent", "rent"),
    ("buy", "buy"),
    ("free", "free"),
    ("ads", "ads"),
)
_WATCH_REGION = re.compile(r"^[A-Z]{2}$")


def parse_watch_providers_payload(
    payload: Mapping[str, Any],
    *,
    media_type: MediaType,
    external_id: str,
    regions: tuple[str, ...],
    image_base_url: str,
) -> ProviderAvailability:
    """Parse TMDB ``/watch/providers`` results into normalized offers.

    TMDB exposes availability per region with one TMDB watch-page link per
    region; there are no per-provider deep links in this payload. Offers are
    returned with that region link and must still pass the server-side host
    allowlist before they are stored or served.
    """

    payload_id = _numeric_id(payload.get("id"))
    if payload_id != external_id:
        raise ProviderPayloadError("TMDB watch providers response does not match the title.")
    results = _payload_mapping(payload.get("results", {}), "watch provider results")
    offers: list[ProviderAvailabilityOffer] = []
    seen: set[tuple[str, str, str, str]] = set()
    for region in regions:
        if not _WATCH_REGION.fullmatch(region):
            continue
        raw_region = results.get(region)
        if not isinstance(raw_region, Mapping):
            continue
        region_mapping = cast(Mapping[str, Any], raw_region)
        raw_link = region_mapping.get("link")
        link = raw_link.strip() if isinstance(raw_link, str) else None
        if not link:
            # Without a permitted link the offer cannot be shown or stored.
            continue
        for key, offer_type in _OFFER_TYPE_KEYS:
            raw_providers = region_mapping.get(key)
            if not isinstance(raw_providers, list):
                continue
            for raw_provider in raw_providers:
                if not isinstance(raw_provider, Mapping):
                    continue
                provider_mapping = cast(Mapping[str, Any], raw_provider)
                try:
                    provider_external_id = _numeric_id(provider_mapping.get("provider_id"))
                except ProviderPayloadError:
                    # Skip malformed provider entries instead of failing the title.
                    continue
                provider_name = _clean_text(provider_mapping.get("provider_name"), max_length=120)
                if provider_name is None:
                    continue
                dedupe_key = (provider_external_id, region, offer_type, link)
                if dedupe_key in seen:
                    continue
                seen.add(dedupe_key)
                quality: AvailabilityQuality = "unknown"
                offers.append(
                    ProviderAvailabilityOffer(
                        provider_external_id=provider_external_id,
                        provider_name=provider_name,
                        provider_logo_url=image_url(
                            image_base_url,
                            provider_mapping.get("logo_path"),
                            "w92",
                        ),
                        region=region,
                        offer_type=offer_type,
                        quality=quality,
                        deep_link_url=link,
                    )
                )
    return ProviderAvailability(
        media_type=media_type,
        external_id=external_id,
        offers=tuple(offers),
    )
