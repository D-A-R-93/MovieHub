from __future__ import annotations

import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.users.models import User, UserIdentity


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, user: User) -> None:
        self._session.add(user)

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        stmt = (
            select(User)
            .options(
                selectinload(User.profile),
                selectinload(User.preferences),
            )
            .where(User.id == user_id)
        )
        return await self._session.scalar(stmt)

    async def get_by_username(self, username: str) -> User | None:
        stmt = (
            select(User)
            .options(
                selectinload(User.profile),
                selectinload(User.preferences),
            )
            .where(func.lower(User.username) == username.strip().lower())
        )
        return await self._session.scalar(stmt)

    async def get_by_email(self, email: str) -> User | None:
        stmt = (
            select(User)
            .options(
                selectinload(User.profile),
                selectinload(User.preferences),
            )
            .where(func.lower(User.email) == email.strip().lower())
        )
        return await self._session.scalar(stmt)

    async def get_by_identifier(self, identifier: str) -> User | None:
        normalized = identifier.strip().lower()
        if "@" in normalized:
            return await self.get_by_email(normalized)
        return await self.get_by_username(normalized)

    async def username_exists(self, username: str) -> bool:
        stmt = select(User.id).where(func.lower(User.username) == username.strip().lower()).limit(1)
        return (await self._session.scalar(stmt)) is not None

    async def email_exists(self, email: str) -> bool:
        stmt = select(User.id).where(func.lower(User.email) == email.strip().lower()).limit(1)
        return (await self._session.scalar(stmt)) is not None

    async def identity_exists(self, provider: str, provider_subject: str) -> bool:
        stmt = (
            select(UserIdentity.id)
            .where(
                UserIdentity.provider == provider,
                UserIdentity.provider_subject == provider_subject,
            )
            .limit(1)
        )
        return (await self._session.scalar(stmt)) is not None

    async def delete_identities(self, user_id: uuid.UUID) -> int:
        stmt = delete(UserIdentity).where(UserIdentity.user_id == user_id)
        result = await self._session.execute(stmt)
        return int(getattr(result, "rowcount", 0) or 0)
