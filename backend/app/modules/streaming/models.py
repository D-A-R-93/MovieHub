from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class StreamingProvider(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Display metadata and server-enforced playback policy for a provider.

    Credentials are never stored in this table; adapters read them from
    server-side configuration.
    """

    __tablename__ = "streaming_providers"
    __table_args__ = (
        CheckConstraint(
            "integration_type IN ('deep_link', 'partner_api', 'manual')",
            name="ck_streaming_providers__integration_type",
        ),
        UniqueConstraint("slug", name="uq_streaming_providers__slug"),
    )

    slug: Mapped[str] = mapped_column(String(60), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    logo_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    homepage_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    integration_type: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="deep_link",
        server_default=text("'deep_link'"),
    )
    watch_party_allowed: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )


class StreamingSource(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "streaming_sources"
    __table_args__ = (
        CheckConstraint(
            "offer_type IN ('flatrate', 'rent', 'buy', 'free', 'ads')",
            name="ck_streaming_sources__offer_type",
        ),
        CheckConstraint(
            "quality IN ('sd', 'hd', 'uhd', 'unknown')",
            name="ck_streaming_sources__quality",
        ),
        CheckConstraint(
            "region ~ '^[A-Z]{2}$'",
            name="ck_streaming_sources__region_format",
        ),
        CheckConstraint(
            "episode_id IS NULL OR season_id IS NULL",
            name="ck_streaming_sources__episode_requires_no_season",
        ),
        CheckConstraint(
            "available_to IS NULL OR available_from IS NULL OR available_to >= available_from",
            name="ck_streaming_sources__availability_window",
        ),
        UniqueConstraint(
            "provider_id",
            "title_id",
            "season_id",
            "episode_id",
            "region",
            "offer_type",
            "quality",
            name="uq_streaming_sources__natural_key",
            postgresql_nulls_not_distinct=True,
        ),
    )

    provider_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "streaming_providers.id",
            ondelete="RESTRICT",
            name="fk_streaming_sources__provider_id__streaming_providers",
        ),
        nullable=False,
    )
    title_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "titles.id",
            ondelete="CASCADE",
            name="fk_streaming_sources__title_id__titles",
        ),
        nullable=False,
    )
    season_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "seasons.id",
            ondelete="CASCADE",
            name="fk_streaming_sources__season_id__seasons",
        ),
        nullable=True,
    )
    episode_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "episodes.id",
            ondelete="CASCADE",
            name="fk_streaming_sources__episode_id__episodes",
        ),
        nullable=True,
    )
    region: Mapped[str] = mapped_column(String(2), nullable=False)
    offer_type: Mapped[str] = mapped_column(String(16), nullable=False)
    quality: Mapped[str] = mapped_column(
        String(8),
        nullable=False,
        default="unknown",
        server_default=text("'unknown'"),
    )
    deep_link_url: Mapped[str] = mapped_column(Text, nullable=False)
    available_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    available_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )


Index(
    "ix_streaming_sources__title_region_offer",
    StreamingSource.title_id,
    StreamingSource.region,
    StreamingSource.offer_type,
    postgresql_where=StreamingSource.is_active.is_(True),
)
Index("ix_streaming_sources__provider_id", StreamingSource.provider_id)
Index(
    "ix_streaming_sources__season_id",
    StreamingSource.season_id,
    postgresql_where=StreamingSource.season_id.is_not(None),
)
Index(
    "ix_streaming_sources__episode_id",
    StreamingSource.episode_id,
    postgresql_where=StreamingSource.episode_id.is_not(None),
)


class Subtitle(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "subtitles"
    __table_args__ = (
        CheckConstraint("format IN ('vtt', 'srt')", name="ck_subtitles__format"),
        CheckConstraint(
            "source IN ('provider', 'licensed', 'user')",
            name="ck_subtitles__source",
        ),
        UniqueConstraint(
            "title_id",
            "episode_id",
            "language",
            "label",
            "source_url",
            name="uq_subtitles__title_episode_language_label_source_url",
            postgresql_nulls_not_distinct=True,
        ),
    )

    title_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("titles.id", ondelete="CASCADE", name="fk_subtitles__title_id__titles"),
        nullable=False,
    )
    episode_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("episodes.id", ondelete="CASCADE", name="fk_subtitles__episode_id__episodes"),
        nullable=True,
    )
    language: Mapped[str] = mapped_column(String(10), nullable=False)
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    format: Mapped[str] = mapped_column(String(8), nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    is_forced: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    is_sdh: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    uploaded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "users.id",
            ondelete="SET NULL",
            name="fk_subtitles__uploaded_by_user_id__users",
        ),
        nullable=True,
    )


Index(
    "ix_subtitles__title_episode_language",
    Subtitle.title_id,
    Subtitle.episode_id,
    Subtitle.language,
)


__all__ = ["StreamingProvider", "StreamingSource", "Subtitle"]
