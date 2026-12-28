from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import Numeric, and_, case, func, literal, literal_column, or_, select
from sqlalchemy import cast as sa_cast
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.modules.catalog.models import (
    Credit,
    Episode,
    EpisodeTranslation,
    Genre,
    GenreTranslation,
    Movie,
    Person,
    PersonTranslation,
    Season,
    SeasonTranslation,
    Title,
    TitleExternalRating,
    TitleGenre,
    TitleTranslation,
    TitleVideo,
    TvShow,
)
from app.modules.catalog.schemas import MediaKind
from app.modules.catalog.search import SearchSort, TitleCursor, TitleFilters, TitleSort

# SmallInteger billing_order maxes out at 32767; the sentinel sorts credits
# without a meaningful order after ordered credits (NULLS LAST semantics).
CREDIT_ORDER_SENTINEL = 100000
_ZERO_NUMERIC = sa_cast(literal(0), Numeric)


def _maybe_uuid(value: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(value)
    except ValueError:
        return None


def _title_page_filters(kind: MediaKind | None) -> list[ColumnElement[bool]]:
    filters: list[ColumnElement[bool]] = [
        Title.deleted_at.is_(None),
        Title.merged_into_title_id.is_(None),
    ]
    if kind is not None:
        filters.append(Title.kind == kind)
    return filters


def _title_filter_conditions(filters: TitleFilters) -> list[ColumnElement[bool]]:
    conditions = _title_page_filters(filters.kind)
    if filters.genre_id is not None:
        conditions.append(
            select(literal(1))
            .where(
                TitleGenre.title_id == Title.id,
                TitleGenre.genre_id == filters.genre_id,
            )
            .exists()
        )
    if filters.year_from is not None:
        conditions.append(Title.first_release_date >= date(filters.year_from, 1, 1))
    if filters.year_to is not None:
        conditions.append(Title.first_release_date <= date(filters.year_to, 12, 31))
    if filters.min_rating is not None:
        conditions.append(Title.vote_average >= filters.min_rating)
    if filters.language is not None:
        conditions.append(Title.original_language == filters.language)
    return conditions


def _title_sort_order(sort: TitleSort) -> tuple[ColumnElement[Any], ...]:
    if sort == "popularity":
        return (Title.popularity.desc(), Title.id.desc())
    if sort == "rating":
        return (Title.vote_average.desc(), Title.vote_count.desc(), Title.id.desc())
    return (Title.first_release_date.desc().nulls_last(), Title.id.desc())


def _title_cursor_condition(sort: TitleSort, cursor: TitleCursor) -> ColumnElement[bool]:
    if sort == "popularity":
        if cursor.after_popularity is None:
            raise ValueError("Popularity cursor is missing its value.")
        return or_(
            Title.popularity < cursor.after_popularity,
            and_(
                Title.popularity == cursor.after_popularity,
                Title.id < cursor.after_id,
            ),
        )
    if sort == "rating":
        if cursor.after_rating is None or cursor.after_vote_count is None:
            raise ValueError("Rating cursor is missing its values.")
        return or_(
            Title.vote_average < cursor.after_rating,
            and_(
                Title.vote_average == cursor.after_rating,
                or_(
                    Title.vote_count < cursor.after_vote_count,
                    and_(
                        Title.vote_count == cursor.after_vote_count,
                        Title.id < cursor.after_id,
                    ),
                ),
            ),
        )
    if cursor.after_release_date is None:
        return and_(Title.first_release_date.is_(None), Title.id < cursor.after_id)
    return or_(
        Title.first_release_date < cursor.after_release_date,
        Title.first_release_date.is_(None),
        and_(
            Title.first_release_date == cursor.after_release_date,
            Title.id < cursor.after_id,
        ),
    )


def _simple_regconfig() -> ColumnElement[Any]:
    return literal_column("'simple'::regconfig")


def _search_norm(expr: Any) -> ColumnElement[Any]:
    return func.mh_search_normalize(expr)


def _search_tsquery(q_norm: str) -> ColumnElement[Any]:
    return func.websearch_to_tsquery(_simple_regconfig(), q_norm)


def _rounded_score(expr: ColumnElement[Any]) -> ColumnElement[Any]:
    return func.round(sa_cast(expr, Numeric), 6)


def _title_translation_search_terms(
    q_norm: str,
    locale: str,
) -> tuple[ColumnElement[bool], ColumnElement[Any]]:
    title_norm = _search_norm(TitleTranslation.title)
    title_tsv = func.to_tsvector(_simple_regconfig(), title_norm)
    overview_norm = _search_norm(func.coalesce(TitleTranslation.overview, literal_column("''")))
    overview_tsv = func.to_tsvector(_simple_regconfig(), overview_norm)
    tsquery = _search_tsquery(q_norm)
    match_condition = or_(
        title_tsv.op("@@")(tsquery),
        overview_tsv.op("@@")(tsquery),
        title_norm.op("%")(q_norm),
    )
    raw_score = (
        func.coalesce(func.ts_rank_cd(title_tsv, tsquery), 0.0) * 3.0
        + func.coalesce(func.ts_rank_cd(overview_tsv, tsquery), 0.0) * 0.75
        + func.similarity(title_norm, q_norm) * 0.5
        + case((title_norm == q_norm, 5.0), else_=0.0)
    )
    locale_weight = case((TitleTranslation.locale == locale, 1.0), else_=0.7)
    return match_condition, _rounded_score(locale_weight * raw_score)


def _title_original_search_terms(
    q_norm: str,
    locale: str,
) -> tuple[ColumnElement[bool], ColumnElement[Any]]:
    title_norm = _search_norm(Title.original_title)
    title_tsv = func.to_tsvector(_simple_regconfig(), title_norm)
    tsquery = _search_tsquery(q_norm)
    match_condition = or_(
        title_tsv.op("@@")(tsquery),
        title_norm.op("%")(q_norm),
    )
    raw_score = (
        func.coalesce(func.ts_rank_cd(title_tsv, tsquery), 0.0) * 3.0
        + func.similarity(title_norm, q_norm) * 0.5
        + case((title_norm == q_norm, 5.0), else_=0.0)
    )
    locale_weight = case((Title.original_language == locale, 1.0), else_=0.7)
    score = _rounded_score(locale_weight * raw_score)
    return match_condition, case((match_condition, score), else_=_ZERO_NUMERIC)


def _person_translation_search_terms(
    q_norm: str,
    locale: str,
) -> tuple[ColumnElement[bool], ColumnElement[Any]]:
    name_norm = _search_norm(PersonTranslation.name)
    name_tsv = func.to_tsvector(_simple_regconfig(), name_norm)
    tsquery = _search_tsquery(q_norm)
    match_condition = or_(
        name_tsv.op("@@")(tsquery),
        name_norm.op("%")(q_norm),
    )
    raw_score = (
        func.coalesce(func.ts_rank_cd(name_tsv, tsquery), 0.0) * 3.0
        + func.similarity(name_norm, q_norm) * 0.5
        + case((name_norm == q_norm, 5.0), else_=0.0)
    )
    locale_weight = case((PersonTranslation.locale == locale, 1.0), else_=0.7)
    return match_condition, _rounded_score(locale_weight * raw_score)


def _person_original_search_terms(
    q_norm: str,
) -> tuple[ColumnElement[bool], ColumnElement[Any]]:
    name_norm = _search_norm(Person.original_name)
    name_tsv = func.to_tsvector(_simple_regconfig(), name_norm)
    tsquery = _search_tsquery(q_norm)
    match_condition = or_(
        name_tsv.op("@@")(tsquery),
        name_norm.op("%")(q_norm),
    )
    raw_score = (
        func.coalesce(func.ts_rank_cd(name_tsv, tsquery), 0.0) * 3.0
        + func.similarity(name_norm, q_norm) * 0.5
        + case((name_norm == q_norm, 5.0), else_=0.0)
    )
    score = _rounded_score(literal(0.8) * raw_score)
    return match_condition, case((match_condition, score), else_=_ZERO_NUMERIC)


class CatalogRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_title_by_id(self, title_id: uuid.UUID) -> Title | None:
        return await self._session.get(Title, title_id)

    async def get_title_by_identifier(self, identifier: str) -> Title | None:
        parsed = _maybe_uuid(identifier)
        if parsed is not None:
            found = await self._session.get(Title, parsed)
            if found is not None:
                return found
        stmt = select(Title).where(Title.slug == identifier)
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def resolve_title_alias(self, title_id: uuid.UUID) -> Title | None:
        current = await self._session.get(Title, title_id)
        seen: set[uuid.UUID] = set()
        while current is not None and current.merged_into_title_id is not None:
            if current.id in seen:
                return None
            seen.add(current.id)
            current = await self._session.get(Title, current.merged_into_title_id)
        return current

    async def get_movie(self, title_id: uuid.UUID) -> Movie | None:
        return await self._session.get(Movie, title_id)

    async def get_tv_show(self, title_id: uuid.UUID) -> TvShow | None:
        return await self._session.get(TvShow, title_id)

    async def list_titles(
        self,
        *,
        filters: TitleFilters,
        sort: TitleSort,
        limit: int,
        cursor: TitleCursor | None,
    ) -> list[Title]:
        conditions = _title_filter_conditions(filters)
        if cursor is not None:
            conditions.append(_title_cursor_condition(sort, cursor))
        stmt = select(Title).where(*conditions).order_by(*_title_sort_order(sort)).limit(limit)
        return list((await self._session.execute(stmt)).scalars().all())

    async def search_titles(
        self,
        *,
        q_norm: str,
        locale: str,
        filters: TitleFilters,
        sort: SearchSort,
        limit: int,
        cursor: TitleCursor | None,
    ) -> list[tuple[Title, Decimal | None]]:
        translation_match, translation_score = _title_translation_search_terms(q_norm, locale)
        # Materialize once: PostgreSQL otherwise inlines this grouped match set and
        # rescans the expensive text scoring for every outer title row.
        matched = (
            select(
                TitleTranslation.title_id.label("title_id"),
                func.max(translation_score).label("score"),
            )
            .where(translation_match)
            .group_by(TitleTranslation.title_id)
            .cte("search_title_matches")
            .prefix_with("MATERIALIZED")
        )
        original_match, original_score = _title_original_search_terms(q_norm, locale)
        conditions = _title_filter_conditions(filters)
        conditions.append(or_(matched.c.score.is_not(None), original_match))
        rank_expr = func.round(
            func.greatest(
                original_score,
                func.coalesce(matched.c.score, _ZERO_NUMERIC),
            ),
            6,
        )
        if sort == "relevance":
            relevance_stmt = (
                select(Title, rank_expr.label("search_rank"))
                .outerjoin(matched, matched.c.title_id == Title.id)
                .where(*conditions)
            )
            if cursor is not None:
                if cursor.after_rank is None:
                    raise ValueError("Relevance cursor is missing its value.")
                relevance_stmt = relevance_stmt.where(
                    or_(
                        rank_expr < cursor.after_rank,
                        and_(rank_expr == cursor.after_rank, Title.id < cursor.after_id),
                    )
                )
            relevance_stmt = relevance_stmt.order_by(rank_expr.desc(), Title.id.desc()).limit(limit)
            rows = (await self._session.execute(relevance_stmt)).all()
            return [(row[0], row[1]) for row in rows]
        list_stmt = (
            select(Title).outerjoin(matched, matched.c.title_id == Title.id).where(*conditions)
        )
        if cursor is not None:
            list_stmt = list_stmt.where(_title_cursor_condition(sort, cursor))
        list_stmt = list_stmt.order_by(*_title_sort_order(sort)).limit(limit)
        titles = list((await self._session.execute(list_stmt)).scalars().all())
        return [(title, None) for title in titles]

    async def get_title_translations_map(
        self,
        title_ids: Sequence[uuid.UUID],
    ) -> dict[uuid.UUID, dict[str, TitleTranslation]]:
        if not title_ids:
            return {}
        rows = (
            await self._session.execute(
                select(TitleTranslation).where(TitleTranslation.title_id.in_(set(title_ids)))
            )
        ).scalars()
        result: dict[uuid.UUID, dict[str, TitleTranslation]] = {}
        for row in rows:
            result.setdefault(row.title_id, {})[row.locale] = row
        return result

    async def get_title_translations(self, title_id: uuid.UUID) -> dict[str, TitleTranslation]:
        return (await self.get_title_translations_map([title_id])).get(title_id, {})

    async def get_title_genres(self, title_id: uuid.UUID) -> list[Genre]:
        stmt = (
            select(Genre)
            .join(TitleGenre, TitleGenre.genre_id == Genre.id)
            .where(TitleGenre.title_id == title_id)
            .order_by(Genre.slug, Genre.id)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def get_genre_translations_map(
        self,
        genre_ids: Sequence[uuid.UUID],
    ) -> dict[uuid.UUID, dict[str, GenreTranslation]]:
        if not genre_ids:
            return {}
        rows = (
            await self._session.execute(
                select(GenreTranslation).where(GenreTranslation.genre_id.in_(set(genre_ids)))
            )
        ).scalars()
        result: dict[uuid.UUID, dict[str, GenreTranslation]] = {}
        for row in rows:
            result.setdefault(row.genre_id, {})[row.locale] = row
        return result

    async def get_genre_translations(self, genre_id: uuid.UUID) -> dict[str, GenreTranslation]:
        return (await self.get_genre_translations_map([genre_id])).get(genre_id, {})

    async def get_genre_by_identifier(self, identifier: str) -> Genre | None:
        parsed = _maybe_uuid(identifier)
        if parsed is not None:
            found = await self._session.get(Genre, parsed)
            if found is not None:
                return found
        stmt = select(Genre).where(Genre.slug == identifier)
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def list_genres(
        self,
        *,
        limit: int,
        after_slug: str | None,
        after_id: uuid.UUID | None,
    ) -> list[Genre]:
        filters: list[ColumnElement[bool]] = []
        if after_slug is not None and after_id is not None:
            filters.append(
                or_(
                    Genre.slug > after_slug,
                    and_(Genre.slug == after_slug, Genre.id > after_id),
                )
            )
        stmt = select(Genre).where(*filters).order_by(Genre.slug.asc(), Genre.id.asc()).limit(limit)
        return list((await self._session.execute(stmt)).scalars().all())

    async def get_person_by_identifier(self, identifier: str) -> Person | None:
        parsed = _maybe_uuid(identifier)
        if parsed is not None:
            found = await self._session.get(Person, parsed)
            if found is not None:
                return found
        stmt = select(Person).where(Person.slug == identifier)
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def resolve_person_alias(self, person_id: uuid.UUID) -> Person | None:
        current = await self._session.get(Person, person_id)
        seen: set[uuid.UUID] = set()
        while current is not None and current.merged_into_person_id is not None:
            if current.id in seen:
                return None
            seen.add(current.id)
            current = await self._session.get(Person, current.merged_into_person_id)
        return current

    async def list_people(
        self,
        *,
        limit: int,
        after_popularity: Decimal | None,
        after_id: uuid.UUID | None,
    ) -> list[Person]:
        filters: list[ColumnElement[bool]] = [Person.merged_into_person_id.is_(None)]
        if after_popularity is not None and after_id is not None:
            filters.append(
                or_(
                    Person.popularity < after_popularity,
                    and_(
                        Person.popularity == after_popularity,
                        Person.id < after_id,
                    ),
                )
            )
        stmt = (
            select(Person)
            .where(*filters)
            .order_by(Person.popularity.desc(), Person.id.desc())
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def search_people(
        self,
        *,
        q_norm: str,
        locale: str,
        limit: int,
        after_rank: Decimal | None,
        after_id: uuid.UUID | None,
    ) -> list[tuple[Person, Decimal | None]]:
        translation_match, translation_score = _person_translation_search_terms(q_norm, locale)
        # Materialized for the same reason as title search: keep the grouped text
        # scoring from being inlined and rescanned per outer person row.
        matched = (
            select(
                PersonTranslation.person_id.label("person_id"),
                func.max(translation_score).label("score"),
            )
            .where(translation_match)
            .group_by(PersonTranslation.person_id)
            .cte("search_person_matches")
            .prefix_with("MATERIALIZED")
        )
        original_match, original_score = _person_original_search_terms(q_norm)
        conditions: list[ColumnElement[bool]] = [
            Person.merged_into_person_id.is_(None),
            or_(matched.c.score.is_not(None), original_match),
        ]
        rank_expr = func.round(
            func.greatest(
                original_score,
                func.coalesce(matched.c.score, _ZERO_NUMERIC),
            ),
            6,
        )
        if after_rank is not None and after_id is not None:
            conditions.append(
                or_(
                    rank_expr < after_rank,
                    and_(rank_expr == after_rank, Person.id < after_id),
                )
            )
        stmt = (
            select(Person, rank_expr.label("search_rank"))
            .outerjoin(matched, matched.c.person_id == Person.id)
            .where(*conditions)
            .order_by(rank_expr.desc(), Person.id.desc())
            .limit(limit)
        )
        rows = (await self._session.execute(stmt)).all()
        return [(row[0], row[1]) for row in rows]

    async def get_person_translations_map(
        self,
        person_ids: Sequence[uuid.UUID],
    ) -> dict[uuid.UUID, dict[str, PersonTranslation]]:
        if not person_ids:
            return {}
        rows = (
            await self._session.execute(
                select(PersonTranslation).where(PersonTranslation.person_id.in_(set(person_ids)))
            )
        ).scalars()
        result: dict[uuid.UUID, dict[str, PersonTranslation]] = {}
        for row in rows:
            result.setdefault(row.person_id, {})[row.locale] = row
        return result

    async def get_person_translations(self, person_id: uuid.UUID) -> dict[str, PersonTranslation]:
        return (await self.get_person_translations_map([person_id])).get(person_id, {})

    async def get_season(self, season_id: uuid.UUID) -> Season | None:
        return await self._session.get(Season, season_id)

    async def list_seasons(
        self,
        *,
        title_id: uuid.UUID,
        limit: int,
        after_season_number: int | None,
        after_id: uuid.UUID | None,
    ) -> list[Season]:
        filters: list[ColumnElement[bool]] = [Season.title_id == title_id]
        if after_season_number is not None and after_id is not None:
            filters.append(
                or_(
                    Season.season_number > after_season_number,
                    and_(
                        Season.season_number == after_season_number,
                        Season.id > after_id,
                    ),
                )
            )
        stmt = (
            select(Season)
            .where(*filters)
            .order_by(Season.season_number.asc(), Season.id.asc())
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def get_season_translations_map(
        self,
        season_ids: Sequence[uuid.UUID],
    ) -> dict[uuid.UUID, dict[str, SeasonTranslation]]:
        if not season_ids:
            return {}
        rows = (
            await self._session.execute(
                select(SeasonTranslation).where(SeasonTranslation.season_id.in_(set(season_ids)))
            )
        ).scalars()
        result: dict[uuid.UUID, dict[str, SeasonTranslation]] = {}
        for row in rows:
            result.setdefault(row.season_id, {})[row.locale] = row
        return result

    async def get_season_translations(
        self,
        season_id: uuid.UUID,
    ) -> dict[str, SeasonTranslation]:
        return (await self.get_season_translations_map([season_id])).get(season_id, {})

    async def list_episodes(
        self,
        *,
        season_id: uuid.UUID,
        limit: int,
        after_episode_number: int | None,
        after_id: uuid.UUID | None,
    ) -> list[Episode]:
        filters: list[ColumnElement[bool]] = [Episode.season_id == season_id]
        if after_episode_number is not None and after_id is not None:
            filters.append(
                or_(
                    Episode.episode_number > after_episode_number,
                    and_(
                        Episode.episode_number == after_episode_number,
                        Episode.id > after_id,
                    ),
                )
            )
        stmt = (
            select(Episode)
            .where(*filters)
            .order_by(Episode.episode_number.asc(), Episode.id.asc())
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def get_episode(self, episode_id: uuid.UUID) -> Episode | None:
        return await self._session.get(Episode, episode_id)

    async def get_episode_context(
        self,
        episode_id: uuid.UUID,
    ) -> tuple[Episode, Season, Title] | None:
        stmt = (
            select(Episode, Season, Title)
            .join(Season, Season.id == Episode.season_id)
            .join(Title, Title.id == Season.title_id)
            .where(Episode.id == episode_id)
        )
        row = (await self._session.execute(stmt)).first()
        if row is None:
            return None
        episode, season, title = row
        return episode, season, title

    async def get_episode_translations_map(
        self,
        episode_ids: Sequence[uuid.UUID],
    ) -> dict[uuid.UUID, dict[str, EpisodeTranslation]]:
        if not episode_ids:
            return {}
        rows = (
            await self._session.execute(
                select(EpisodeTranslation).where(
                    EpisodeTranslation.episode_id.in_(set(episode_ids))
                )
            )
        ).scalars()
        result: dict[uuid.UUID, dict[str, EpisodeTranslation]] = {}
        for row in rows:
            result.setdefault(row.episode_id, {})[row.locale] = row
        return result

    async def get_episode_translations(
        self,
        episode_id: uuid.UUID,
    ) -> dict[str, EpisodeTranslation]:
        return (await self.get_episode_translations_map([episode_id])).get(episode_id, {})

    async def list_title_credits(
        self,
        *,
        title_id: uuid.UUID,
        limit: int,
        after_credit_type: str | None,
        after_order: int | None,
        after_id: uuid.UUID | None,
    ) -> list[tuple[Credit, Person]]:
        effective_order = func.coalesce(Credit.billing_order, CREDIT_ORDER_SENTINEL)
        filters: list[ColumnElement[bool]] = [Credit.title_id == title_id]
        if after_credit_type is not None and after_order is not None and after_id is not None:
            filters.append(
                or_(
                    Credit.credit_type > after_credit_type,
                    and_(
                        Credit.credit_type == after_credit_type,
                        or_(
                            effective_order > after_order,
                            and_(
                                effective_order == after_order,
                                Credit.id > after_id,
                            ),
                        ),
                    ),
                )
            )
        stmt = (
            select(Credit, Person)
            .join(Person, Person.id == Credit.person_id)
            .where(*filters)
            .order_by(
                Credit.credit_type.asc(),
                effective_order.asc(),
                Credit.id.asc(),
            )
            .limit(limit)
        )
        rows = (await self._session.execute(stmt)).all()
        return [(row[0], row[1]) for row in rows]

    async def list_person_credits(
        self,
        *,
        person_id: uuid.UUID,
        limit: int,
        after_credit_type: str | None,
        after_order: int | None,
        after_id: uuid.UUID | None,
    ) -> list[tuple[Credit, Title]]:
        effective_order = func.coalesce(Credit.billing_order, CREDIT_ORDER_SENTINEL)
        filters: list[ColumnElement[bool]] = [
            Credit.person_id == person_id,
            Title.deleted_at.is_(None),
            Title.merged_into_title_id.is_(None),
        ]
        if after_credit_type is not None and after_order is not None and after_id is not None:
            filters.append(
                or_(
                    Credit.credit_type > after_credit_type,
                    and_(
                        Credit.credit_type == after_credit_type,
                        or_(
                            effective_order > after_order,
                            and_(
                                effective_order == after_order,
                                Credit.id > after_id,
                            ),
                        ),
                    ),
                )
            )
        stmt = (
            select(Credit, Title)
            .join(Title, Title.id == Credit.title_id)
            .where(*filters)
            .order_by(
                Credit.credit_type.asc(),
                effective_order.asc(),
                Credit.id.asc(),
            )
            .limit(limit)
        )
        rows = (await self._session.execute(stmt)).all()
        return [(row[0], row[1]) for row in rows]

    async def list_title_external_ratings(
        self,
        *,
        title_id: uuid.UUID,
        limit: int,
        after_provider: str | None,
        after_id: uuid.UUID | None,
    ) -> list[TitleExternalRating]:
        filters: list[ColumnElement[bool]] = [TitleExternalRating.title_id == title_id]
        if after_provider is not None and after_id is not None:
            filters.append(
                or_(
                    TitleExternalRating.provider > after_provider,
                    and_(
                        TitleExternalRating.provider == after_provider,
                        TitleExternalRating.id > after_id,
                    ),
                )
            )
        stmt = (
            select(TitleExternalRating)
            .where(*filters)
            .order_by(TitleExternalRating.provider.asc(), TitleExternalRating.id.asc())
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def list_title_videos(
        self,
        *,
        title_id: uuid.UUID,
        limit: int,
        after_video_type: str | None,
        after_id: uuid.UUID | None,
    ) -> list[TitleVideo]:
        filters: list[ColumnElement[bool]] = [TitleVideo.title_id == title_id]
        if after_video_type is not None and after_id is not None:
            filters.append(
                or_(
                    TitleVideo.video_type > after_video_type,
                    and_(
                        TitleVideo.video_type == after_video_type,
                        TitleVideo.id > after_id,
                    ),
                )
            )
        stmt = (
            select(TitleVideo)
            .where(*filters)
            .order_by(TitleVideo.video_type.asc(), TitleVideo.id.asc())
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())
