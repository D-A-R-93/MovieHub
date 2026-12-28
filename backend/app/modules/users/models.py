from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CHAR,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("username ~ '^[a-z0-9_]{3,32}$'", name="ck_users__username_format"),
        CheckConstraint("role IN ('user', 'moderator', 'admin')", name="ck_users__role"),
        CheckConstraint("status IN ('active', 'suspended', 'deleted')", name="ck_users__status"),
    )

    username: Mapped[str] = mapped_column(String(32), nullable=False)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    password_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    role: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="user",
        server_default=text("'user'"),
    )
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="active",
        server_default=text("'active'"),
    )
    email_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    profile: Mapped[UserProfile] = relationship(
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    preferences: Mapped[UserPreferences] = relationship(
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    identities: Mapped[list[UserIdentity]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


Index("uq_users__username_lower", func.lower(User.username), unique=True)
Index(
    "uq_users__email_lower",
    func.lower(User.email),
    unique=True,
    postgresql_where=User.email.is_not(None),
)


class UserProfile(TimestampMixin, Base):
    __tablename__ = "user_profiles"
    __table_args__ = (
        CheckConstraint("locale IN ('fa', 'en')", name="ck_user_profiles__locale"),
        CheckConstraint(
            "profile_visibility IN ('public', 'followers', 'private')",
            name="ck_user_profiles__profile_visibility",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "users.id",
            ondelete="CASCADE",
            name="fk_user_profiles__user_id__users",
        ),
        primary_key=True,
    )
    display_name: Mapped[str] = mapped_column(String(80), nullable=False)
    bio: Mapped[str | None] = mapped_column(String(500), nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    banner_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    locale: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
        default="fa",
        server_default=text("'fa'"),
    )
    profile_visibility: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="public",
        server_default=text("'public'"),
    )

    user: Mapped[User] = relationship(back_populates="profile")


class UserPreferences(Base):
    __tablename__ = "user_preferences"
    __table_args__ = (
        CheckConstraint(
            "preferred_locale IN ('fa', 'en')",
            name="ck_user_preferences__preferred_locale",
        ),
        CheckConstraint(
            "preferred_region IS NULL OR preferred_region ~ '^[A-Z]{2}$'",
            name="ck_user_preferences__preferred_region_format",
        ),
        CheckConstraint(
            "spoiler_level IN ('none', 'moderate', 'strict')",
            name="ck_user_preferences__spoiler_level",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "users.id",
            ondelete="CASCADE",
            name="fk_user_preferences__user_id__users",
        ),
        primary_key=True,
    )
    preferred_locale: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
        default="fa",
        server_default=text("'fa'"),
    )
    preferred_region: Mapped[str | None] = mapped_column(CHAR(2), nullable=True)
    spoiler_level: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="moderate",
        server_default=text("'moderate'"),
    )
    autoplay_trailers: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    reduced_motion: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    recommendation_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    user: Mapped[User] = relationship(back_populates="preferences")


class UserIdentity(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "user_identities"
    __table_args__ = (
        CheckConstraint(
            "provider IN ('telegram', 'google', 'email')",
            name="ck_user_identities__provider",
        ),
        UniqueConstraint(
            "provider",
            "provider_subject",
            name="uq_user_identities__provider_provider_subject",
        ),
        UniqueConstraint(
            "user_id",
            "provider",
            name="uq_user_identities__user_id_provider",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "users.id",
            ondelete="CASCADE",
            name="fk_user_identities__user_id__users",
        ),
        nullable=False,
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    provider_subject: Mapped[str] = mapped_column(String(191), nullable=False)
    provider_username: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    last_used_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    user: Mapped[User] = relationship(back_populates="identities")
