from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utcnow
from app.db.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin


class Title(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "titles"
    __table_args__ = (
        CheckConstraint("kind IN ('movie', 'tv_show')", name="ck_titles__kind"),
        CheckConstraint(
            "status IN ('announced', 'in_production', 'post_production', 'released', "
            "'returning_series', 'ended', 'canceled')",
            name="ck_titles__status",
        ),
        CheckConstraint("popularity >= 0", name="ck_titles__popularity_nonnegative"),
        CheckConstraint("vote_average BETWEEN 0 AND 10", name="ck_titles__vote_average_range"),
        CheckConstraint("vote_count >= 0", name="ck_titles__vote_count_nonnegative"),
        CheckConstraint(
            "merged_into_title_id IS NULL OR merged_into_title_id <> id",
            name="ck_titles__merged_into_not_self",
        ),
        UniqueConstraint("slug", name="uq_titles__slug"),
    )

    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    slug: Mapped[str] = mapped_column(String(160), nullable=False)
    original_title: Mapped[str] = mapped_column(String(500), nullable=False)
    original_language: Mapped[str] = mapped_column(String(10), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="announced",
        server_default=text("'announced'"),
    )
    first_release_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    popularity: Mapped[Decimal] = mapped_column(
        Numeric(10, 3),
        nullable=False,
        default=Decimal("0"),
        server_default=text("0"),
    )
    vote_average: Mapped[Decimal] = mapped_column(
        Numeric(3, 1),
        nullable=False,
        default=Decimal("0"),
        server_default=text("0"),
    )
    vote_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    poster_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    backdrop_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    merged_into_title_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "titles.id",
            ondelete="SET NULL",
            name="fk_titles__merged_into_title_id__titles",
        ),
        nullable=True,
    )
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


Index(
    "ix_titles__kind_popularity",
    Title.kind,
    Title.popularity.desc(),
    postgresql_where=Title.deleted_at.is_(None),
)
Index(
    "ix_titles__first_release_date",
    Title.first_release_date.desc(),
    postgresql_where=Title.deleted_at.is_(None),
)
Index("ix_titles__original_language", Title.original_language)
Index("ix_titles__merged_into_title_id", Title.merged_into_title_id)


class Movie(TimestampMixin, Base):
    __tablename__ = "movies"
    __table_args__ = (
        CheckConstraint(
            "runtime_minutes IS NULL OR runtime_minutes > 0",
            name="ck_movies__runtime_minutes_positive",
        ),
        CheckConstraint("budget IS NULL OR budget >= 0", name="ck_movies__budget_nonnegative"),
        CheckConstraint("revenue IS NULL OR revenue >= 0", name="ck_movies__revenue_nonnegative"),
    )

    title_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("titles.id", ondelete="CASCADE", name="fk_movies__title_id__titles"),
        primary_key=True,
    )
    runtime_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    budget: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    revenue: Mapped[int | None] = mapped_column(BigInteger, nullable=True)


class TvShow(TimestampMixin, Base):
    __tablename__ = "tv_shows"
    __table_args__ = (
        CheckConstraint(
            "number_of_seasons IS NULL OR number_of_seasons >= 0",
            name="ck_tv_shows__number_of_seasons_nonnegative",
        ),
        CheckConstraint(
            "number_of_episodes IS NULL OR number_of_episodes >= 0",
            name="ck_tv_shows__number_of_episodes_nonnegative",
        ),
    )

    title_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("titles.id", ondelete="CASCADE", name="fk_tv_shows__title_id__titles"),
        primary_key=True,
    )
    last_air_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    number_of_seasons: Mapped[int | None] = mapped_column(Integer, nullable=True)
    number_of_episodes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    in_production: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )


class TitleTranslation(Base):
    __tablename__ = "title_translations"

    title_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("titles.id", ondelete="CASCADE", name="fk_title_translations__title_id__titles"),
        primary_key=True,
    )
    locale: Mapped[str] = mapped_column(String(10), primary_key=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    overview: Mapped[str | None] = mapped_column(Text, nullable=True)
    tagline: Mapped[str | None] = mapped_column(String(500), nullable=True)


Index("ix_title_translations__locale_title", TitleTranslation.locale, TitleTranslation.title)


class Genre(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "genres"
    __table_args__ = (UniqueConstraint("slug", name="uq_genres__slug"),)

    slug: Mapped[str] = mapped_column(String(80), nullable=False)


class GenreTranslation(Base):
    __tablename__ = "genre_translations"

    genre_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("genres.id", ondelete="CASCADE", name="fk_genre_translations__genre_id__genres"),
        primary_key=True,
    )
    locale: Mapped[str] = mapped_column(String(10), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)


Index(
    "uq_genre_translations__locale_name_lower",
    GenreTranslation.locale,
    func.lower(GenreTranslation.name),
    unique=True,
)


class TitleGenre(CreatedAtMixin, Base):
    __tablename__ = "title_genres"

    title_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("titles.id", ondelete="CASCADE", name="fk_title_genres__title_id__titles"),
        primary_key=True,
    )
    genre_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("genres.id", ondelete="CASCADE", name="fk_title_genres__genre_id__genres"),
        primary_key=True,
    )


Index("ix_title_genres__genre_id", TitleGenre.genre_id)


class Person(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "people"
    __table_args__ = (
        CheckConstraint("popularity >= 0", name="ck_people__popularity_nonnegative"),
        CheckConstraint(
            "deathday IS NULL OR birthday IS NULL OR deathday >= birthday",
            name="ck_people__death_day_not_before_birth",
        ),
        CheckConstraint(
            "merged_into_person_id IS NULL OR merged_into_person_id <> id",
            name="ck_people__merged_into_not_self",
        ),
        UniqueConstraint("slug", name="uq_people__slug"),
    )

    slug: Mapped[str] = mapped_column(String(160), nullable=False)
    original_name: Mapped[str] = mapped_column(String(300), nullable=False)
    known_for_department: Mapped[str | None] = mapped_column(String(32), nullable=True)
    birthday: Mapped[date | None] = mapped_column(Date, nullable=True)
    deathday: Mapped[date | None] = mapped_column(Date, nullable=True)
    place_of_birth: Mapped[str | None] = mapped_column(String(255), nullable=True)
    profile_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    popularity: Mapped[Decimal] = mapped_column(
        Numeric(10, 3),
        nullable=False,
        default=Decimal("0"),
        server_default=text("0"),
    )
    merged_into_person_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "people.id",
            ondelete="SET NULL",
            name="fk_people__merged_into_person_id__people",
        ),
        nullable=True,
    )


Index("ix_people__merged_into_person_id", Person.merged_into_person_id)
Index("ix_people__original_name", Person.original_name)


class PersonTranslation(Base):
    __tablename__ = "person_translations"

    person_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "people.id",
            ondelete="CASCADE",
            name="fk_person_translations__person_id__people",
        ),
        primary_key=True,
    )
    locale: Mapped[str] = mapped_column(String(10), primary_key=True)
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    biography: Mapped[str | None] = mapped_column(Text, nullable=True)


class Credit(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "credits"
    __table_args__ = (
        CheckConstraint("credit_type IN ('cast', 'crew')", name="ck_credits__credit_type"),
        CheckConstraint(
            "(credit_type = 'cast' AND job IS NULL) OR (credit_type = 'crew' AND job IS NOT NULL)",
            name="ck_credits__cast_or_crew_fields",
        ),
        CheckConstraint(
            "billing_order IS NULL OR billing_order >= 0",
            name="ck_credits__billing_order_nonnegative",
        ),
    )

    title_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("titles.id", ondelete="CASCADE", name="fk_credits__title_id__titles"),
        nullable=False,
    )
    person_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("people.id", ondelete="RESTRICT", name="fk_credits__person_id__people"),
        nullable=False,
    )
    credit_type: Mapped[str] = mapped_column(String(8), nullable=False)
    character_name: Mapped[str | None] = mapped_column(String(300), nullable=True)
    job: Mapped[str | None] = mapped_column(String(100), nullable=True)
    department: Mapped[str | None] = mapped_column(String(100), nullable=True)
    billing_order: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)


Index(
    "uq_credits__title_person_type_job_character",
    Credit.title_id,
    Credit.person_id,
    Credit.credit_type,
    func.coalesce(Credit.job, ""),
    func.coalesce(Credit.character_name, ""),
    unique=True,
)
Index("ix_credits__title_type_order", Credit.title_id, Credit.credit_type, Credit.billing_order)
Index("ix_credits__person_type", Credit.person_id, Credit.credit_type)


class Season(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "seasons"
    __table_args__ = (
        CheckConstraint("season_number >= 0", name="ck_seasons__season_number_nonnegative"),
        CheckConstraint(
            "episode_count IS NULL OR episode_count >= 0",
            name="ck_seasons__episode_count_nonnegative",
        ),
        UniqueConstraint(
            "title_id",
            "season_number",
            name="uq_seasons__title_id_season_number",
        ),
    )

    title_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tv_shows.title_id", ondelete="CASCADE", name="fk_seasons__title_id__tv_shows"),
        nullable=False,
    )
    season_number: Mapped[int] = mapped_column(Integer, nullable=False)
    air_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    episode_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    poster_url: Mapped[str | None] = mapped_column(Text, nullable=True)


class SeasonTranslation(Base):
    __tablename__ = "season_translations"

    season_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "seasons.id",
            ondelete="CASCADE",
            name="fk_season_translations__season_id__seasons",
        ),
        primary_key=True,
    )
    locale: Mapped[str] = mapped_column(String(10), primary_key=True)
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    overview: Mapped[str | None] = mapped_column(Text, nullable=True)


class Episode(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "episodes"
    __table_args__ = (
        CheckConstraint("episode_number >= 1", name="ck_episodes__episode_number_positive"),
        CheckConstraint(
            "runtime_minutes IS NULL OR runtime_minutes > 0",
            name="ck_episodes__runtime_minutes_positive",
        ),
        UniqueConstraint(
            "season_id",
            "episode_number",
            name="uq_episodes__season_id_episode_number",
        ),
    )

    season_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("seasons.id", ondelete="CASCADE", name="fk_episodes__season_id__seasons"),
        nullable=False,
    )
    episode_number: Mapped[int] = mapped_column(Integer, nullable=False)
    air_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    runtime_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    still_url: Mapped[str | None] = mapped_column(Text, nullable=True)


Index("ix_episodes__season_id_air_date", Episode.season_id, Episode.air_date)


class EpisodeTranslation(Base):
    __tablename__ = "episode_translations"

    episode_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "episodes.id",
            ondelete="CASCADE",
            name="fk_episode_translations__episode_id__episodes",
        ),
        primary_key=True,
    )
    locale: Mapped[str] = mapped_column(String(10), primary_key=True)
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    overview: Mapped[str | None] = mapped_column(Text, nullable=True)


class TitleExternalId(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "title_external_ids"
    __table_args__ = (
        CheckConstraint(
            "media_type IN ('movie', 'tv_show')",
            name="ck_title_external_ids__media_type",
        ),
        UniqueConstraint(
            "provider",
            "media_type",
            "external_id",
            name="uq_title_external_ids__provider_media_type_external_id",
        ),
        UniqueConstraint(
            "title_id",
            "provider",
            "media_type",
            name="uq_title_external_ids__title_id_provider_media_type",
        ),
    )

    title_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "titles.id",
            ondelete="CASCADE",
            name="fk_title_external_ids__title_id__titles",
        ),
        nullable=False,
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    media_type: Mapped[str] = mapped_column(String(16), nullable=False)
    external_id: Mapped[str] = mapped_column(String(191), nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class TitleExternalRating(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "title_external_ratings"
    __table_args__ = (
        CheckConstraint(
            "max_score > 0 AND score >= 0 AND score <= max_score",
            name="ck_title_external_ratings__score_range",
        ),
        CheckConstraint(
            "vote_count IS NULL OR vote_count >= 0",
            name="ck_title_external_ratings__vote_count_nonnegative",
        ),
        UniqueConstraint(
            "title_id",
            "provider",
            name="uq_title_external_ratings__title_id_provider",
        ),
    )

    title_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "titles.id",
            ondelete="CASCADE",
            name="fk_title_external_ratings__title_id__titles",
        ),
        nullable=False,
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    score: Mapped[Decimal] = mapped_column(Numeric(6, 3), nullable=False)
    max_score: Mapped[Decimal] = mapped_column(Numeric(6, 3), nullable=False)
    vote_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        server_default=func.now(),
    )


class TitleVideo(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "title_videos"
    __table_args__ = (
        CheckConstraint(
            "video_type IN ('trailer', 'teaser', 'clip', 'featurette', 'other')",
            name="ck_title_videos__video_type",
        ),
        UniqueConstraint(
            "provider",
            "external_video_id",
            name="uq_title_videos__provider_external_video_id",
        ),
    )

    title_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("titles.id", ondelete="CASCADE", name="fk_title_videos__title_id__titles"),
        nullable=False,
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    external_video_id: Mapped[str] = mapped_column(String(128), nullable=False)
    video_type: Mapped[str] = mapped_column(String(16), nullable=False)
    name: Mapped[str | None] = mapped_column(String(300), nullable=True)
    language: Mapped[str | None] = mapped_column(String(10), nullable=True)
    is_official: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    thumbnail_url: Mapped[str | None] = mapped_column(Text, nullable=True)


Index("ix_title_videos__title_id_video_type", TitleVideo.title_id, TitleVideo.video_type)


class CatalogSyncRun(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "catalog_sync_runs"
    __table_args__ = (
        CheckConstraint(
            "job_type IN ('full', 'incremental', 'refresh')",
            name="ck_catalog_sync_runs__job_type",
        ),
        CheckConstraint(
            "status IN ('running', 'succeeded', 'partial', 'failed')",
            name="ck_catalog_sync_runs__status",
        ),
        CheckConstraint(
            "items_processed >= 0",
            name="ck_catalog_sync_runs__items_processed_nonnegative",
        ),
        CheckConstraint(
            "items_created >= 0",
            name="ck_catalog_sync_runs__items_created_nonnegative",
        ),
        CheckConstraint(
            "items_updated >= 0",
            name="ck_catalog_sync_runs__items_updated_nonnegative",
        ),
        CheckConstraint(
            "items_skipped >= 0",
            name="ck_catalog_sync_runs__items_skipped_nonnegative",
        ),
        CheckConstraint(
            "items_failed >= 0",
            name="ck_catalog_sync_runs__items_failed_nonnegative",
        ),
        CheckConstraint(
            "finished_at IS NULL OR finished_at >= started_at",
            name="ck_catalog_sync_runs__finished_after_started",
        ),
    )

    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    job_type: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="running",
        server_default=text("'running'"),
    )
    cursor: Mapped[str | None] = mapped_column(Text, nullable=True)
    items_processed: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    items_created: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    items_updated: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    items_skipped: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    items_failed: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    error_summary: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    triggered_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "users.id",
            ondelete="SET NULL",
            name="fk_catalog_sync_runs__triggered_by_user_id__users",
        ),
        nullable=True,
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        server_default=func.now(),
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


Index(
    "uq_catalog_sync_runs__provider_job_type_running",
    CatalogSyncRun.provider,
    CatalogSyncRun.job_type,
    unique=True,
    postgresql_where=CatalogSyncRun.status == "running",
)
Index(
    "ix_catalog_sync_runs__provider_started_at",
    CatalogSyncRun.provider,
    CatalogSyncRun.started_at.desc(),
)
Index(
    "ix_catalog_sync_runs__status_running",
    CatalogSyncRun.status,
    postgresql_where=CatalogSyncRun.status == "running",
)
Index("ix_catalog_sync_runs__triggered_by_user_id", CatalogSyncRun.triggered_by_user_id)


class UserFavorite(CreatedAtMixin, Base):
    __tablename__ = "user_favorites"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE", name="fk_user_favorites__user_id__users"),
        primary_key=True,
    )
    title_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("titles.id", ondelete="CASCADE", name="fk_user_favorites__title_id__titles"),
        primary_key=True,
    )


Index(
    "ix_user_favorites__title_id_created_at",
    UserFavorite.title_id,
    UserFavorite.created_at.desc(),
)
Index(
    "ix_user_favorites__user_id_created_at",
    UserFavorite.user_id,
    UserFavorite.created_at.desc(),
)


class UserFavoriteGenre(CreatedAtMixin, Base):
    __tablename__ = "user_favorite_genres"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE", name="fk_user_favorite_genres__user_id__users"),
        primary_key=True,
    )
    genre_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "genres.id",
            ondelete="CASCADE",
            name="fk_user_favorite_genres__genre_id__genres",
        ),
        primary_key=True,
    )


Index("ix_user_favorite_genres__genre_id", UserFavoriteGenre.genre_id)


class UserFavoritePerson(CreatedAtMixin, Base):
    __tablename__ = "user_favorite_people"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE", name="fk_user_favorite_people__user_id__users"),
        primary_key=True,
    )
    person_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "people.id",
            ondelete="CASCADE",
            name="fk_user_favorite_people__person_id__people",
        ),
        primary_key=True,
    )


Index("ix_user_favorite_people__person_id", UserFavoritePerson.person_id)
