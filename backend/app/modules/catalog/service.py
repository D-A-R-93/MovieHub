from __future__ import annotations

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, cast

from app.core.errors import AppError
from app.modules.catalog import pagination
from app.modules.catalog.models import (
    Credit,
    Episode,
    EpisodeTranslation,
    Genre,
    GenreTranslation,
    Person,
    PersonTranslation,
    Season,
    SeasonTranslation,
    Title,
    TitleExternalRating,
    TitleTranslation,
    TitleVideo,
)
from app.modules.catalog.repository import CREDIT_ORDER_SENTINEL, CatalogRepository
from app.modules.catalog.schemas import (
    CreditPerson,
    CreditTitle,
    EpisodePage,
    EpisodeSummary,
    ExternalRatingItem,
    ExternalRatingPage,
    GenrePage,
    GenreSummary,
    MediaKind,
    MovieDetails,
    PersonCreditItem,
    PersonCreditPage,
    PersonDetail,
    PersonPage,
    PersonSummary,
    SeasonPage,
    SeasonSummary,
    TitleCreditItem,
    TitleCreditPage,
    TitleDetail,
    TitlePage,
    TitleSummary,
    TvShowDetails,
    VideoItem,
    VideoPage,
)
from app.modules.catalog.search import (
    SearchSort,
    TitleCursor,
    TitleFilters,
    TitleSort,
    normalize_search_text,
)


@dataclass(frozen=True, slots=True)
class _LocalizedTitle:
    title: str
    overview: str | None
    tagline: str | None
    locale: str


_NO_GENRE_ID = uuid.UUID(int=0)


def _invalid_cursor_error() -> AppError:
    return AppError(400, "invalid_cursor", "Invalid pagination cursor.")


def _invalid_filter(location: str, message: str) -> AppError:
    return AppError(
        422,
        "validation_error",
        "Request validation failed.",
        details=[{"location": location, "message": message, "type": "value_error"}],
    )


def _validate_year_range(year_from: int | None, year_to: int | None) -> None:
    if year_from is not None and year_to is not None and year_from > year_to:
        raise _invalid_filter(
            "query.year_from",
            "year_from must be less than or equal to year_to",
        )


def _build_title_filters(
    *,
    kind: MediaKind | None,
    genre_id: uuid.UUID | None,
    year_from: int | None,
    year_to: int | None,
    min_rating: float | None,
    language: str | None,
) -> TitleFilters:
    _validate_year_range(year_from, year_to)
    return TitleFilters(
        kind=kind,
        genre_id=genre_id,
        year_from=year_from,
        year_to=year_to,
        min_rating=Decimal(str(min_rating)) if min_rating is not None else None,
        language=language.strip().lower() if language is not None else None,
    )


def _title_fingerprint_context(
    *,
    filters: TitleFilters,
    genre: str | None,
    sort: TitleSort | SearchSort,
    extra: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    context: dict[str, Any] = {
        "kind": filters.kind,
        "genre": genre.strip().lower() if genre is not None else None,
        "year_from": filters.year_from,
        "year_to": filters.year_to,
        "min_rating": str(filters.min_rating) if filters.min_rating is not None else None,
        "language": filters.language,
        "sort": sort,
    }
    if extra:
        context.update(extra)
    return context


def _nonnegative_cursor_decimal(payload: dict[str, Any], key: str) -> Decimal:
    value = pagination.cursor_decimal(payload, key)
    if value < 0:
        raise _invalid_cursor_error()
    return value


def _title_cursor_from_payload(
    payload: dict[str, Any],
    *,
    sort: TitleSort | SearchSort,
) -> TitleCursor:
    after_id = pagination.cursor_uuid(payload, "id")
    if sort == "popularity":
        return TitleCursor(
            after_id=after_id,
            after_popularity=_nonnegative_cursor_decimal(payload, "p"),
        )
    if sort == "rating":
        rating = _nonnegative_cursor_decimal(payload, "r")
        if rating > Decimal("10"):
            raise _invalid_cursor_error()
        vote_count = pagination.cursor_int(payload, "vc")
        if vote_count < 0:
            raise _invalid_cursor_error()
        return TitleCursor(
            after_id=after_id,
            after_rating=rating,
            after_vote_count=vote_count,
        )
    if sort == "release_date":
        return TitleCursor(
            after_id=after_id,
            after_release_date=pagination.cursor_date(payload, "d"),
        )
    return TitleCursor(
        after_id=after_id,
        after_rank=_nonnegative_cursor_decimal(payload, "rk"),
    )


def _next_title_cursor(title: Title, *, sort: TitleSort, fingerprint: str) -> str:
    if sort == "rating":
        payload: dict[str, Any] = {
            "r": str(title.vote_average),
            "vc": title.vote_count,
            "id": str(title.id),
            "f": fingerprint,
        }
    elif sort == "release_date":
        payload = {
            "d": title.first_release_date.isoformat() if title.first_release_date else None,
            "id": str(title.id),
            "f": fingerprint,
        }
    else:
        payload = {
            "p": str(title.popularity),
            "id": str(title.id),
            "f": fingerprint,
        }
    return pagination.encode_cursor(payload)


def _next_relevance_cursor(
    *,
    title_id: uuid.UUID,
    rank: Decimal,
    fingerprint: str,
) -> str:
    return pagination.encode_cursor({"rk": str(rank), "id": str(title_id), "f": fingerprint})


def _locale_order(
    requested: str,
    original_language: str | None,
    available: Mapping[str, object],
) -> list[str]:
    order: list[str] = []
    for candidate in (requested, original_language, "en", "fa"):
        if candidate and candidate in available and candidate not in order:
            order.append(candidate)
    for candidate in sorted(available):
        if candidate not in order:
            order.append(candidate)
    return order


def _choose_locale(
    requested: str,
    original_language: str | None,
    available: Mapping[str, object],
) -> str | None:
    order = _locale_order(requested, original_language, available)
    return order[0] if order else None


def _localize_title_fields(
    title: Title,
    translations: Mapping[str, TitleTranslation],
    requested: str,
) -> _LocalizedTitle:
    chosen = _choose_locale(requested, title.original_language, translations)
    if chosen is None:
        return _LocalizedTitle(
            title=title.original_title,
            overview=None,
            tagline=None,
            locale=title.original_language or "und",
        )
    translation = translations[chosen]
    return _LocalizedTitle(
        title=translation.title,
        overview=translation.overview,
        tagline=translation.tagline,
        locale=chosen,
    )


def _localize_genre_name(
    genre: Genre,
    translations: Mapping[str, GenreTranslation],
    requested: str,
) -> tuple[str, str]:
    chosen = _choose_locale(requested, None, translations)
    if chosen is None:
        return genre.slug, "und"
    return translations[chosen].name, chosen


def _localize_person(
    person: Person,
    translations: Mapping[str, PersonTranslation],
    requested: str,
) -> tuple[str, str | None, str]:
    chosen = _choose_locale(requested, None, translations)
    if chosen is None:
        return person.original_name, None, "und"
    translation = translations[chosen]
    return translation.name, translation.biography, chosen


def _localize_season(
    season: Season,
    translations: Mapping[str, SeasonTranslation],
    requested: str,
    original_language: str,
) -> tuple[str, str | None, str]:
    chosen = _choose_locale(requested, original_language, translations)
    if chosen is None:
        return f"Season {season.season_number}", None, "en"
    translation = translations[chosen]
    return translation.name, translation.overview, chosen


def _localize_episode(
    episode: Episode,
    translations: Mapping[str, EpisodeTranslation],
    requested: str,
    original_language: str,
) -> tuple[str, str | None, str]:
    chosen = _choose_locale(requested, original_language, translations)
    if chosen is None:
        return f"Episode {episode.episode_number}", None, "en"
    translation = translations[chosen]
    return translation.name, translation.overview, chosen


def _title_not_found(expected_kind: MediaKind | None) -> AppError:
    if expected_kind == "movie":
        message = "Movie not found."
    elif expected_kind == "tv_show":
        message = "TV show not found."
    else:
        message = "Title not found."
    return AppError(404, "not_found", message)


def _not_found(message: str) -> AppError:
    return AppError(404, "not_found", message)


def _effective_order(credit: Credit) -> int:
    if credit.billing_order is None:
        return CREDIT_ORDER_SENTINEL
    return int(credit.billing_order)


def _summary_from(
    title: Title,
    translations: Mapping[str, TitleTranslation],
    requested: str,
) -> TitleSummary:
    localized = _localize_title_fields(title, translations, requested)
    return TitleSummary(
        id=title.id,
        kind=cast(MediaKind, title.kind),
        slug=title.slug,
        title=localized.title,
        original_title=title.original_title,
        original_language=title.original_language,
        status=title.status,
        first_release_date=title.first_release_date,
        popularity=float(title.popularity),
        vote_average=float(title.vote_average),
        vote_count=title.vote_count,
        poster_url=title.poster_url,
        backdrop_url=title.backdrop_url,
        overview=localized.overview,
        tagline=localized.tagline,
        localized_locale=localized.locale,
    )


def _genre_summary(
    genre: Genre,
    translations: Mapping[str, GenreTranslation],
    requested: str,
) -> GenreSummary:
    name, locale = _localize_genre_name(genre, translations, requested)
    return GenreSummary(
        id=genre.id,
        slug=genre.slug,
        name=name,
        localized_locale=locale,
    )


def _person_summary_from(
    person: Person,
    translations: Mapping[str, PersonTranslation],
    requested: str,
) -> PersonSummary:
    name, _biography, locale = _localize_person(person, translations, requested)
    return PersonSummary(
        id=person.id,
        slug=person.slug,
        name=name,
        original_name=person.original_name,
        localized_locale=locale,
        known_for_department=person.known_for_department,
        profile_url=person.profile_url,
        popularity=float(person.popularity),
    )


def _season_summary_from(
    season: Season,
    translations: Mapping[str, SeasonTranslation],
    requested: str,
    original_language: str,
) -> SeasonSummary:
    name, overview, locale = _localize_season(
        season,
        translations,
        requested,
        original_language,
    )
    return SeasonSummary(
        id=season.id,
        title_id=season.title_id,
        season_number=season.season_number,
        name=name,
        overview=overview,
        localized_locale=locale,
        air_date=season.air_date,
        episode_count=season.episode_count,
        poster_url=season.poster_url,
    )


def _episode_summary_from(
    episode: Episode,
    season: Season,
    translations: Mapping[str, EpisodeTranslation],
    requested: str,
    original_language: str,
) -> EpisodeSummary:
    name, overview, locale = _localize_episode(
        episode,
        translations,
        requested,
        original_language,
    )
    return EpisodeSummary(
        id=episode.id,
        title_id=season.title_id,
        season_id=season.id,
        season_number=season.season_number,
        episode_number=episode.episode_number,
        name=name,
        overview=overview,
        localized_locale=locale,
        air_date=episode.air_date,
        runtime_minutes=episode.runtime_minutes,
        still_url=episode.still_url,
    )


class CatalogService:
    def __init__(self, repository: CatalogRepository) -> None:
        self._repo = repository

    async def _get_canonical_title(
        self,
        identifier: str,
        *,
        expected_kind: MediaKind | None = None,
    ) -> Title:
        record = await self._repo.get_title_by_identifier(identifier)
        if record is None:
            raise _title_not_found(expected_kind)
        canonical = await self._repo.resolve_title_alias(record.id)
        if canonical is None or canonical.deleted_at is not None:
            raise _title_not_found(expected_kind)
        if expected_kind is not None and canonical.kind != expected_kind:
            raise _title_not_found(expected_kind)
        return canonical

    async def _get_canonical_person(self, identifier: str) -> Person:
        record = await self._repo.get_person_by_identifier(identifier)
        if record is None:
            raise _not_found("Person not found.")
        canonical = await self._repo.resolve_person_alias(record.id)
        if canonical is None:
            raise _not_found("Person not found.")
        return canonical

    async def _resolve_filter_genre_id(self, genre: str | None) -> uuid.UUID | None:
        if genre is None:
            return None
        record = await self._repo.get_genre_by_identifier(genre)
        return record.id if record is not None else _NO_GENRE_ID

    async def list_titles(
        self,
        *,
        locale: str,
        limit: int,
        cursor: str | None,
        kind: MediaKind | None = None,
        genre: str | None = None,
        year_from: int | None = None,
        year_to: int | None = None,
        min_rating: float | None = None,
        language: str | None = None,
        sort: TitleSort = "popularity",
    ) -> TitlePage:
        genre_id = await self._resolve_filter_genre_id(genre)
        filters = _build_title_filters(
            kind=kind,
            genre_id=genre_id,
            year_from=year_from,
            year_to=year_to,
            min_rating=min_rating,
            language=language,
        )
        fingerprint = pagination.cursor_fingerprint(
            _title_fingerprint_context(filters=filters, genre=genre, sort=sort)
        )
        cursor_state = None
        if cursor is not None:
            payload = pagination.decode_cursor(cursor)
            pagination.verify_cursor_fingerprint(payload, fingerprint)
            cursor_state = _title_cursor_from_payload(payload, sort=sort)
        rows = await self._repo.list_titles(
            filters=filters,
            sort=sort,
            limit=limit + 1,
            cursor=cursor_state,
        )
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        translations = await self._repo.get_title_translations_map([row.id for row in page_rows])
        items = [_summary_from(row, translations.get(row.id, {}), locale) for row in page_rows]
        next_cursor = None
        if has_more and page_rows:
            next_cursor = _next_title_cursor(
                page_rows[-1],
                sort=sort,
                fingerprint=fingerprint,
            )
        return TitlePage(items=items, next_cursor=next_cursor)

    async def search_titles(
        self,
        *,
        q: str,
        locale: str,
        limit: int,
        cursor: str | None,
        kind: MediaKind | None = None,
        genre: str | None = None,
        year_from: int | None = None,
        year_to: int | None = None,
        min_rating: float | None = None,
        language: str | None = None,
        sort: SearchSort = "relevance",
    ) -> TitlePage:
        _validate_year_range(year_from, year_to)
        q_norm = normalize_search_text(q)
        if not q_norm:
            return TitlePage(items=[], next_cursor=None)
        genre_id = await self._resolve_filter_genre_id(genre)
        filters = _build_title_filters(
            kind=kind,
            genre_id=genre_id,
            year_from=year_from,
            year_to=year_to,
            min_rating=min_rating,
            language=language,
        )
        fingerprint = pagination.cursor_fingerprint(
            _title_fingerprint_context(
                filters=filters,
                genre=genre,
                sort=sort,
                extra={"scope": "search/titles", "q": q_norm, "locale": locale},
            )
        )
        cursor_state = None
        if cursor is not None:
            payload = pagination.decode_cursor(cursor)
            pagination.verify_cursor_fingerprint(payload, fingerprint)
            cursor_state = _title_cursor_from_payload(payload, sort=sort)
        rows = await self._repo.search_titles(
            q_norm=q_norm,
            locale=locale,
            filters=filters,
            sort=sort,
            limit=limit + 1,
            cursor=cursor_state,
        )
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        translations = await self._repo.get_title_translations_map(
            [title.id for title, _rank in page_rows]
        )
        items = [
            _summary_from(title, translations.get(title.id, {}), locale)
            for title, _rank in page_rows
        ]
        next_cursor = None
        if has_more and page_rows:
            last_title, last_rank = page_rows[-1]
            if sort == "relevance":
                if last_rank is None:
                    raise RuntimeError("Relevance search result is missing its rank.")
                next_cursor = _next_relevance_cursor(
                    title_id=last_title.id,
                    rank=last_rank,
                    fingerprint=fingerprint,
                )
            else:
                next_cursor = _next_title_cursor(
                    last_title,
                    sort=sort,
                    fingerprint=fingerprint,
                )
        return TitlePage(items=items, next_cursor=next_cursor)

    async def get_title(
        self,
        identifier: str,
        *,
        locale: str,
        expected_kind: MediaKind | None = None,
    ) -> TitleDetail:
        title = await self._get_canonical_title(identifier, expected_kind=expected_kind)
        translations = await self._repo.get_title_translations(title.id)
        summary = _summary_from(title, translations, locale)

        genres = await self._repo.get_title_genres(title.id)
        genre_translations = await self._repo.get_genre_translations_map(
            [genre.id for genre in genres]
        )
        genre_items = [
            _genre_summary(genre, genre_translations.get(genre.id, {}), locale) for genre in genres
        ]

        movie_details: MovieDetails | None = None
        tv_details: TvShowDetails | None = None
        if title.kind == "movie":
            movie = await self._repo.get_movie(title.id)
            if movie is not None:
                movie_details = MovieDetails(
                    runtime_minutes=movie.runtime_minutes,
                    budget=movie.budget,
                    revenue=movie.revenue,
                )
        else:
            tv_show = await self._repo.get_tv_show(title.id)
            if tv_show is not None:
                tv_details = TvShowDetails(
                    last_air_date=tv_show.last_air_date,
                    number_of_seasons=tv_show.number_of_seasons,
                    number_of_episodes=tv_show.number_of_episodes,
                    in_production=tv_show.in_production,
                )

        return TitleDetail(
            **summary.model_dump(),
            genres=genre_items,
            movie=movie_details,
            tv_show=tv_details,
        )

    async def list_genres(
        self,
        *,
        locale: str,
        limit: int,
        cursor: str | None,
    ) -> GenrePage:
        after_slug = None
        after_id = None
        if cursor is not None:
            payload = pagination.decode_cursor(cursor)
            after_slug = pagination.cursor_str(payload, "s")
            after_id = pagination.cursor_uuid(payload, "id")
        rows = await self._repo.list_genres(
            limit=limit + 1,
            after_slug=after_slug,
            after_id=after_id,
        )
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        translations = await self._repo.get_genre_translations_map([row.id for row in page_rows])
        items = [_genre_summary(row, translations.get(row.id, {}), locale) for row in page_rows]
        next_cursor = None
        if has_more and page_rows:
            last = page_rows[-1]
            next_cursor = pagination.encode_cursor({"s": last.slug, "id": str(last.id)})
        return GenrePage(items=items, next_cursor=next_cursor)

    async def get_genre(self, identifier: str, *, locale: str) -> GenreSummary:
        genre = await self._repo.get_genre_by_identifier(identifier)
        if genre is None:
            raise _not_found("Genre not found.")
        translations = await self._repo.get_genre_translations(genre.id)
        return _genre_summary(genre, translations, locale)

    async def list_people(
        self,
        *,
        locale: str,
        limit: int,
        cursor: str | None,
    ) -> PersonPage:
        after_popularity = None
        after_id = None
        if cursor is not None:
            payload = pagination.decode_cursor(cursor)
            after_popularity = pagination.cursor_decimal(payload, "p")
            after_id = pagination.cursor_uuid(payload, "id")
        rows = await self._repo.list_people(
            limit=limit + 1,
            after_popularity=after_popularity,
            after_id=after_id,
        )
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        translations = await self._repo.get_person_translations_map([row.id for row in page_rows])
        items = [
            _person_summary_from(row, translations.get(row.id, {}), locale) for row in page_rows
        ]
        next_cursor = None
        if has_more and page_rows:
            last = page_rows[-1]
            next_cursor = pagination.encode_cursor({"p": str(last.popularity), "id": str(last.id)})
        return PersonPage(items=items, next_cursor=next_cursor)

    async def search_people(
        self,
        *,
        q: str,
        locale: str,
        limit: int,
        cursor: str | None,
    ) -> PersonPage:
        q_norm = normalize_search_text(q)
        if not q_norm:
            return PersonPage(items=[], next_cursor=None)
        fingerprint = pagination.cursor_fingerprint(
            {"scope": "search/people", "q": q_norm, "locale": locale}
        )
        after_rank = None
        after_id = None
        if cursor is not None:
            payload = pagination.decode_cursor(cursor)
            pagination.verify_cursor_fingerprint(payload, fingerprint)
            after_rank = _nonnegative_cursor_decimal(payload, "rk")
            after_id = pagination.cursor_uuid(payload, "id")
        rows = await self._repo.search_people(
            q_norm=q_norm,
            locale=locale,
            limit=limit + 1,
            after_rank=after_rank,
            after_id=after_id,
        )
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        translations = await self._repo.get_person_translations_map(
            [person.id for person, _rank in page_rows]
        )
        items = [
            _person_summary_from(person, translations.get(person.id, {}), locale)
            for person, _rank in page_rows
        ]
        next_cursor = None
        if has_more and page_rows:
            last_person, last_rank = page_rows[-1]
            if last_rank is None:
                raise RuntimeError("People search result is missing its rank.")
            next_cursor = pagination.encode_cursor(
                {"rk": str(last_rank), "id": str(last_person.id), "f": fingerprint}
            )
        return PersonPage(items=items, next_cursor=next_cursor)

    async def get_person(self, identifier: str, *, locale: str) -> PersonDetail:
        person = await self._get_canonical_person(identifier)
        translations = await self._repo.get_person_translations(person.id)
        _localized_name, biography, _chosen = _localize_person(person, translations, locale)
        summary = _person_summary_from(person, translations, locale)
        return PersonDetail(
            **summary.model_dump(),
            biography=biography,
            birthday=person.birthday,
            deathday=person.deathday,
            place_of_birth=person.place_of_birth,
        )

    async def list_seasons(
        self,
        identifier: str,
        *,
        locale: str,
        limit: int,
        cursor: str | None,
    ) -> SeasonPage:
        title = await self._get_canonical_title(identifier, expected_kind="tv_show")
        after_number = None
        after_id = None
        if cursor is not None:
            payload = pagination.decode_cursor(cursor)
            after_number = pagination.cursor_int(payload, "n")
            after_id = pagination.cursor_uuid(payload, "id")
        rows = await self._repo.list_seasons(
            title_id=title.id,
            limit=limit + 1,
            after_season_number=after_number,
            after_id=after_id,
        )
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        translations = await self._repo.get_season_translations_map([row.id for row in page_rows])
        items = [
            _season_summary_from(
                row,
                translations.get(row.id, {}),
                locale,
                title.original_language,
            )
            for row in page_rows
        ]
        next_cursor = None
        if has_more and page_rows:
            last = page_rows[-1]
            next_cursor = pagination.encode_cursor({"n": last.season_number, "id": str(last.id)})
        return SeasonPage(items=items, next_cursor=next_cursor)

    async def get_season(self, season_id: uuid.UUID, *, locale: str) -> SeasonSummary:
        season = await self._repo.get_season(season_id)
        if season is None:
            raise _not_found("Season not found.")
        title = await self._repo.get_title_by_id(season.title_id)
        if title is None or title.deleted_at is not None:
            raise _not_found("Season not found.")
        translations = await self._repo.get_season_translations(season.id)
        return _season_summary_from(season, translations, locale, title.original_language)

    async def list_episodes(
        self,
        season_id: uuid.UUID,
        *,
        locale: str,
        limit: int,
        cursor: str | None,
    ) -> EpisodePage:
        season = await self._repo.get_season(season_id)
        if season is None:
            raise _not_found("Season not found.")
        title = await self._repo.get_title_by_id(season.title_id)
        if title is None or title.deleted_at is not None:
            raise _not_found("Season not found.")
        after_number = None
        after_id = None
        if cursor is not None:
            payload = pagination.decode_cursor(cursor)
            after_number = pagination.cursor_int(payload, "n")
            after_id = pagination.cursor_uuid(payload, "id")
        rows = await self._repo.list_episodes(
            season_id=season.id,
            limit=limit + 1,
            after_episode_number=after_number,
            after_id=after_id,
        )
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        translations = await self._repo.get_episode_translations_map([row.id for row in page_rows])
        items = [
            _episode_summary_from(
                row,
                season,
                translations.get(row.id, {}),
                locale,
                title.original_language,
            )
            for row in page_rows
        ]
        next_cursor = None
        if has_more and page_rows:
            last = page_rows[-1]
            next_cursor = pagination.encode_cursor({"n": last.episode_number, "id": str(last.id)})
        return EpisodePage(items=items, next_cursor=next_cursor)

    async def get_episode(self, episode_id: uuid.UUID, *, locale: str) -> EpisodeSummary:
        context = await self._repo.get_episode_context(episode_id)
        if context is None:
            raise _not_found("Episode not found.")
        episode, season, title = context
        if title.deleted_at is not None:
            raise _not_found("Episode not found.")
        translations = await self._repo.get_episode_translations(episode.id)
        return _episode_summary_from(
            episode,
            season,
            translations,
            locale,
            title.original_language,
        )

    async def list_title_credits(
        self,
        identifier: str,
        *,
        locale: str,
        limit: int,
        cursor: str | None,
    ) -> TitleCreditPage:
        title = await self._get_canonical_title(identifier)
        after_credit_type = None
        after_order = None
        after_id = None
        if cursor is not None:
            payload = pagination.decode_cursor(cursor)
            after_credit_type = pagination.cursor_str(payload, "ct")
            after_order = pagination.cursor_int(payload, "o")
            after_id = pagination.cursor_uuid(payload, "id")
            if after_credit_type not in {"cast", "crew"} or after_order < 0:
                raise AppError(400, "invalid_cursor", "Invalid pagination cursor.")
        rows = await self._repo.list_title_credits(
            title_id=title.id,
            limit=limit + 1,
            after_credit_type=after_credit_type,
            after_order=after_order,
            after_id=after_id,
        )
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        translations = await self._repo.get_person_translations_map(
            [person.id for _credit, person in page_rows]
        )
        items: list[TitleCreditItem] = []
        for credit, person in page_rows:
            name, _biography, person_locale = _localize_person(
                person,
                translations.get(person.id, {}),
                locale,
            )
            items.append(
                TitleCreditItem(
                    id=credit.id,
                    credit_type=credit.credit_type,
                    character_name=credit.character_name,
                    job=credit.job,
                    department=credit.department,
                    billing_order=credit.billing_order,
                    person=CreditPerson(
                        id=person.id,
                        slug=person.slug,
                        name=name,
                        localized_locale=person_locale,
                        profile_url=person.profile_url,
                    ),
                )
            )
        next_cursor = None
        if has_more and page_rows:
            last_credit = page_rows[-1][0]
            next_cursor = pagination.encode_cursor(
                {
                    "ct": last_credit.credit_type,
                    "o": _effective_order(last_credit),
                    "id": str(last_credit.id),
                }
            )
        return TitleCreditPage(items=items, next_cursor=next_cursor)

    async def list_person_credits(
        self,
        identifier: str,
        *,
        locale: str,
        limit: int,
        cursor: str | None,
    ) -> PersonCreditPage:
        person = await self._get_canonical_person(identifier)
        after_credit_type = None
        after_order = None
        after_id = None
        if cursor is not None:
            payload = pagination.decode_cursor(cursor)
            after_credit_type = pagination.cursor_str(payload, "ct")
            after_order = pagination.cursor_int(payload, "o")
            after_id = pagination.cursor_uuid(payload, "id")
            if after_credit_type not in {"cast", "crew"} or after_order < 0:
                raise AppError(400, "invalid_cursor", "Invalid pagination cursor.")
        rows = await self._repo.list_person_credits(
            person_id=person.id,
            limit=limit + 1,
            after_credit_type=after_credit_type,
            after_order=after_order,
            after_id=after_id,
        )
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        title_ids = [title.id for _credit, title in page_rows]
        title_translations = await self._repo.get_title_translations_map(title_ids)
        items: list[PersonCreditItem] = []
        for credit, title in page_rows:
            localized = _localize_title_fields(
                title,
                title_translations.get(title.id, {}),
                locale,
            )
            items.append(
                PersonCreditItem(
                    id=credit.id,
                    credit_type=credit.credit_type,
                    character_name=credit.character_name,
                    job=credit.job,
                    department=credit.department,
                    billing_order=credit.billing_order,
                    title=CreditTitle(
                        id=title.id,
                        kind=cast(MediaKind, title.kind),
                        slug=title.slug,
                        title=localized.title,
                        localized_locale=localized.locale,
                        poster_url=title.poster_url,
                        first_release_date=title.first_release_date,
                    ),
                )
            )
        next_cursor = None
        if has_more and page_rows:
            last_credit = page_rows[-1][0]
            next_cursor = pagination.encode_cursor(
                {
                    "ct": last_credit.credit_type,
                    "o": _effective_order(last_credit),
                    "id": str(last_credit.id),
                }
            )
        return PersonCreditPage(items=items, next_cursor=next_cursor)

    async def list_external_ratings(
        self,
        identifier: str,
        *,
        limit: int,
        cursor: str | None,
    ) -> ExternalRatingPage:
        title = await self._get_canonical_title(identifier)
        after_provider = None
        after_id = None
        if cursor is not None:
            payload = pagination.decode_cursor(cursor)
            after_provider = pagination.cursor_str(payload, "pr")
            after_id = pagination.cursor_uuid(payload, "id")
        rows = await self._repo.list_title_external_ratings(
            title_id=title.id,
            limit=limit + 1,
            after_provider=after_provider,
            after_id=after_id,
        )
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        items = [_external_rating_item(row) for row in page_rows]
        next_cursor = None
        if has_more and page_rows:
            last_rating = page_rows[-1]
            next_cursor = pagination.encode_cursor(
                {"pr": last_rating.provider, "id": str(last_rating.id)}
            )
        return ExternalRatingPage(items=items, next_cursor=next_cursor)

    async def list_videos(
        self,
        identifier: str,
        *,
        limit: int,
        cursor: str | None,
    ) -> VideoPage:
        title = await self._get_canonical_title(identifier)
        after_video_type = None
        after_id = None
        if cursor is not None:
            payload = pagination.decode_cursor(cursor)
            after_video_type = pagination.cursor_str(payload, "vt")
            after_id = pagination.cursor_uuid(payload, "id")
        rows = await self._repo.list_title_videos(
            title_id=title.id,
            limit=limit + 1,
            after_video_type=after_video_type,
            after_id=after_id,
        )
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        items = [_video_item(row) for row in page_rows]
        next_cursor = None
        if has_more and page_rows:
            last_video = page_rows[-1]
            next_cursor = pagination.encode_cursor(
                {"vt": last_video.video_type, "id": str(last_video.id)}
            )
        return VideoPage(items=items, next_cursor=next_cursor)


def _external_rating_item(rating: TitleExternalRating) -> ExternalRatingItem:
    return ExternalRatingItem(
        provider=rating.provider,
        score=float(rating.score),
        max_score=float(rating.max_score),
        vote_count=rating.vote_count,
        source_url=rating.source_url,
        fetched_at=rating.fetched_at,
    )


def _video_item(video: TitleVideo) -> VideoItem:
    return VideoItem(
        id=video.id,
        provider=video.provider,
        external_video_id=video.external_video_id,
        video_type=video.video_type,
        name=video.name,
        language=video.language,
        is_official=video.is_official,
        published_at=video.published_at,
        thumbnail_url=video.thumbnail_url,
    )
