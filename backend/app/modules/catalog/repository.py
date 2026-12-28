from __future__ import annotations

import uuid
from collections.abc import Sequence
from decimal import Decimal
from typing import Literal

from sqlalchemy import and_, func, or_, select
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

MediaKind = Literal["movie", "tv_show"]

# SmallInteger billing_order maxes out at 32767; the sentinel sorts credits
# without a meaningful order after ordered credits (NULLS LAST semantics).
CREDIT_ORDER_SENTINEL = 100000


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
        kind: MediaKind | None,
        limit: int,
        after_popularity: Decimal | None,
        after_id: uuid.UUID | None,
    ) -> list[Title]:
        filters = _title_page_filters(kind)
        if after_popularity is not None and after_id is not None:
            filters.append(
                or_(
                    Title.popularity < after_popularity,
                    and_(
                        Title.popularity == after_popularity,
                        Title.id < after_id,
                    ),
                )
            )
        stmt = (
            select(Title)
            .where(*filters)
            .order_by(Title.popularity.desc(), Title.id.desc())
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())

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
