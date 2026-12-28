from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.time import utcnow
from app.modules.users.models import User
from app.modules.users.schemas import PreferencesUpdateRequest, ProfileUpdateRequest

_PROFILE_FIELDS = frozenset(
    {
        "display_name",
        "bio",
        "avatar_url",
        "banner_url",
        "locale",
        "profile_visibility",
    }
)
_PREFERENCES_FIELDS = frozenset(
    {
        "preferred_locale",
        "preferred_region",
        "spoiler_level",
        "autoplay_trailers",
        "reduced_motion",
        "recommendation_enabled",
    }
)


class UserService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def update_profile(self, user: User, payload: ProfileUpdateRequest) -> User:
        profile = user.profile
        if profile is None:
            raise AppError(404, "not_found", "User profile was not found.")
        changed = False
        for field_name in payload.model_fields_set & _PROFILE_FIELDS:
            setattr(profile, field_name, getattr(payload, field_name))
            changed = True
        if changed:
            profile.updated_at = utcnow()
            await self._session.commit()
        return user

    async def update_preferences(self, user: User, payload: PreferencesUpdateRequest) -> User:
        preferences = user.preferences
        if preferences is None:
            raise AppError(404, "not_found", "User preferences were not found.")
        changed = False
        for field_name in payload.model_fields_set & _PREFERENCES_FIELDS:
            setattr(preferences, field_name, getattr(payload, field_name))
            changed = True
        if changed:
            preferences.updated_at = utcnow()
            await self._session.commit()
        return user
