from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.modules.streaming.models import StreamingProvider, StreamingSource, Subtitle


class StreamingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @property
    def session(self) -> AsyncSession:
        return self._session

    async def get_provider_by_slug(self, slug: str) -> StreamingProvider | None:
        return (
            await self._session.execute(
                select(StreamingProvider).where(StreamingProvider.slug == slug)
            )
        ).scalar_one_or_none()

    async def get_provider_by_id(self, provider_id: uuid.UUID) -> StreamingProvider | None:
        return await self._session.get(StreamingProvider, provider_id)

    async def find_source(
        self,
        *,
        provider_id: uuid.UUID,
        title_id: uuid.UUID,
        season_id: uuid.UUID | None,
        episode_id: uuid.UUID | None,
        region: str,
        offer_type: str,
        quality: str,
    ) -> StreamingSource | None:
        stmt = select(StreamingSource).where(
            StreamingSource.provider_id == provider_id,
            StreamingSource.title_id == title_id,
            *self._target_conditions(season_id, episode_id),
            StreamingSource.region == region,
            StreamingSource.offer_type == offer_type,
            StreamingSource.quality == quality,
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def list_active_availability(
        self,
        *,
        title_id: uuid.UUID,
        region: str,
        offer_type: str | None,
        quality: str | None,
        season_id: uuid.UUID | None,
        episode_id: uuid.UUID | None,
        today: date,
    ) -> list[tuple[StreamingSource, StreamingProvider]]:
        conditions: list[ColumnElement[bool]] = [
            StreamingSource.title_id == title_id,
            StreamingSource.region == region,
            StreamingSource.is_active.is_(True),
            StreamingProvider.is_active.is_(True),
            (StreamingSource.available_from.is_(None)) | (StreamingSource.available_from <= today),
            (StreamingSource.available_to.is_(None)) | (StreamingSource.available_to >= today),
        ]
        if offer_type is not None:
            conditions.append(StreamingSource.offer_type == offer_type)
        if quality is not None:
            conditions.append(StreamingSource.quality == quality)
        if season_id is not None:
            conditions.append(
                (StreamingSource.season_id == season_id)
                | (StreamingSource.season_id.is_(None) & StreamingSource.episode_id.is_(None))
            )
        elif episode_id is not None:
            conditions.append(
                (StreamingSource.episode_id == episode_id)
                | (StreamingSource.season_id.is_(None) & StreamingSource.episode_id.is_(None))
            )
        else:
            conditions.append(
                StreamingSource.season_id.is_(None) & StreamingSource.episode_id.is_(None)
            )
        stmt = (
            select(StreamingSource, StreamingProvider)
            .join(StreamingProvider, StreamingProvider.id == StreamingSource.provider_id)
            .where(*conditions)
            .order_by(
                StreamingProvider.name.asc(),
                StreamingSource.offer_type.asc(),
                StreamingSource.quality.asc(),
                StreamingSource.id.asc(),
            )
        )
        rows = (await self._session.execute(stmt)).all()
        return [(row[0], row[1]) for row in rows]

    async def list_subtitles(
        self,
        *,
        title_id: uuid.UUID,
        episode_id: uuid.UUID | None,
    ) -> list[Subtitle]:
        target = (
            Subtitle.episode_id == episode_id
            if episode_id is not None
            else Subtitle.episode_id.is_(None)
        )
        stmt = (
            select(Subtitle)
            .where(Subtitle.title_id == title_id, target)
            .order_by(Subtitle.language.asc(), Subtitle.label.asc(), Subtitle.id.asc())
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def find_subtitle(
        self,
        *,
        title_id: uuid.UUID,
        episode_id: uuid.UUID | None,
        language: str,
        label: str,
        source_url: str,
    ) -> Subtitle | None:
        target = (
            Subtitle.episode_id == episode_id
            if episode_id is not None
            else Subtitle.episode_id.is_(None)
        )
        stmt = select(Subtitle).where(
            Subtitle.title_id == title_id,
            target,
            Subtitle.language == language,
            Subtitle.label == label,
            Subtitle.source_url == source_url,
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    @staticmethod
    def _target_conditions(
        season_id: uuid.UUID | None,
        episode_id: uuid.UUID | None,
    ) -> tuple[ColumnElement[bool], ColumnElement[bool]]:
        season_condition = (
            StreamingSource.season_id == season_id
            if season_id is not None
            else StreamingSource.season_id.is_(None)
        )
        episode_condition = (
            StreamingSource.episode_id == episode_id
            if episode_id is not None
            else StreamingSource.episode_id.is_(None)
        )
        return season_condition, episode_condition


__all__ = ["StreamingRepository"]
