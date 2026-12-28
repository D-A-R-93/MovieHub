from __future__ import annotations

from app.db.base import Base
from app.modules.audit.models import AuditLog
from app.modules.auth.models import AuthSession
from app.modules.catalog.models import (
    CatalogSyncRun,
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
    TitleExternalId,
    TitleExternalRating,
    TitleGenre,
    TitleTranslation,
    TitleVideo,
    TvShow,
    UserFavorite,
    UserFavoriteGenre,
    UserFavoritePerson,
)
from app.modules.streaming.models import StreamingProvider, StreamingSource, Subtitle
from app.modules.users.models import User, UserIdentity, UserPreferences, UserProfile

__all__ = [
    "AuditLog",
    "AuthSession",
    "Base",
    "CatalogSyncRun",
    "Credit",
    "Episode",
    "EpisodeTranslation",
    "Genre",
    "GenreTranslation",
    "Movie",
    "Person",
    "PersonTranslation",
    "Season",
    "SeasonTranslation",
    "StreamingProvider",
    "StreamingSource",
    "Subtitle",
    "Title",
    "TitleExternalId",
    "TitleExternalRating",
    "TitleGenre",
    "TitleTranslation",
    "TitleVideo",
    "TvShow",
    "User",
    "UserFavorite",
    "UserFavoriteGenre",
    "UserFavoritePerson",
    "UserIdentity",
    "UserPreferences",
    "UserProfile",
]
