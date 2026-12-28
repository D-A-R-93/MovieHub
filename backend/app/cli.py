from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.db.engine import create_database_engine
from app.db.session import create_session_factory
from app.modules.audit.repository import AuditRepository
from app.modules.users.repository import UserRepository


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.cli",
        description="MovieHub operational commands.",
    )
    subcommands = parser.add_subparsers(dest="command", required=True)
    promote = subcommands.add_parser(
        "promote-admin",
        help="Promote an existing active user to the admin role.",
    )
    promote.add_argument("identifier", help="Existing username or email address.")
    return parser


async def _promote_admin_with_session(session: AsyncSession, identifier: str) -> int:
    users = UserRepository(session)
    user = await users.get_by_identifier(identifier)
    if user is None:
        print(f"No user found for identifier: {identifier}", file=sys.stderr)
        return 1
    if user.status != "active" or user.deleted_at is not None:
        print(
            f"User '{user.username}' is not active and cannot be promoted.",
            file=sys.stderr,
        )
        return 1
    if user.role == "admin":
        print(f"User '{user.username}' is already an admin.")
        return 0

    user.role = "admin"
    audit = AuditRepository(session)
    audit.add(
        action="admin.bootstrap_promoted",
        actor_user_id=None,
        entity_type="user",
        entity_id=user.id,
        metadata={"role": "admin"},
    )
    await session.commit()
    print(f"Promoted user '{user.username}' to admin.")
    return 0


async def promote_admin(identifier: str, settings: Settings) -> int:
    engine = create_database_engine(settings)
    factory = create_session_factory(engine)
    try:
        async with factory() as session:
            return await _promote_admin_with_session(session, identifier)
    finally:
        await engine.dispose()


async def run(argv: Sequence[str] | None = None, *, settings: Settings | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    resolved_settings = settings or get_settings()
    if args.command == "promote-admin":
        return await promote_admin(str(args.identifier), resolved_settings)
    parser.error(f"Unknown command: {args.command}")
    return 2


def main(argv: Sequence[str] | None = None) -> int:
    settings = get_settings()
    configure_logging(settings)
    return asyncio.run(run(argv, settings=settings))


if __name__ == "__main__":
    raise SystemExit(main())
