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
from app.modules.catalog.sync import JobType, run_catalog_sync
from app.modules.streaming.sync import run_availability_sync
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
    sync = subcommands.add_parser(
        "sync-catalog",
        help="Run a TMDB catalog sync job (requires TMDB_API_KEY).",
    )
    sync.add_argument(
        "job_type",
        nargs="?",
        default="incremental",
        choices=("full", "incremental", "refresh"),
        help="Sync scope (default: incremental).",
    )
    availability = subcommands.add_parser(
        "sync-availability",
        help="Sync streaming availability from the configured metadata provider.",
    )
    availability.add_argument(
        "--regions",
        default=None,
        help=("Comma-separated ISO 3166-1 alpha-2 codes (default: STREAMING_REGIONS)."),
    )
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


async def sync_catalog(job_type: JobType, settings: Settings) -> int:
    engine = create_database_engine(settings)
    factory = create_session_factory(engine)
    try:
        async with factory() as session:
            result = await run_catalog_sync(session, settings, job_type)
    finally:
        await engine.dispose()

    status = str(result.get("status", "unknown"))
    if status == "not_configured":
        print(str(result.get("message", "Catalog provider is not configured.")), file=sys.stderr)
        return 1
    if status == "already_running":
        print(str(result.get("message", "Catalog sync is already running.")), file=sys.stderr)
        return 1
    summary = (
        f"Catalog sync {status}: processed={result.get('items_processed', 0)} "
        f"created={result.get('items_created', 0)} updated={result.get('items_updated', 0)} "
        f"skipped={result.get('items_skipped', 0)} failed={result.get('items_failed', 0)}"
    )
    print(summary)
    error_summary = result.get("error_summary")
    if isinstance(error_summary, str) and error_summary:
        print(f"Errors: {error_summary}", file=sys.stderr)
    return 0 if status == "succeeded" else 1


async def sync_availability(regions: Sequence[str] | None, settings: Settings) -> int:
    engine = create_database_engine(settings)
    factory = create_session_factory(engine)
    try:
        async with factory() as session:
            result = await run_availability_sync(session, settings, regions=regions)
    finally:
        await engine.dispose()

    status = str(result.get("status", "unknown"))
    if status == "not_configured":
        print(
            str(result.get("message", "Availability provider is not configured.")),
            file=sys.stderr,
        )
        return 1
    summary = (
        f"Availability sync {status}: processed={result.get('items_processed', 0)} "
        f"created={result.get('items_created', 0)} updated={result.get('items_updated', 0)} "
        f"skipped={result.get('items_skipped', 0)} "
        f"deactivated={result.get('items_deactivated', 0)} "
        f"failed={result.get('items_failed', 0)}"
    )
    print(summary)
    error_summary = result.get("error_summary")
    if isinstance(error_summary, str) and error_summary:
        print(f"Errors: {error_summary}", file=sys.stderr)
    return 0 if status == "succeeded" else 1


async def run(argv: Sequence[str] | None = None, *, settings: Settings | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    resolved_settings = settings or get_settings()
    if args.command == "promote-admin":
        return await promote_admin(str(args.identifier), resolved_settings)
    if args.command == "sync-catalog":
        job_type: JobType = args.job_type
        return await sync_catalog(job_type, resolved_settings)
    if args.command == "sync-availability":
        raw_regions = args.regions
        regions: list[str] | None = None
        if raw_regions is not None:
            regions = [item.strip() for item in str(raw_regions).split(",") if item.strip()]
        return await sync_availability(regions, resolved_settings)
    parser.error(f"Unknown command: {args.command}")
    return 2


def main(argv: Sequence[str] | None = None) -> int:
    settings = get_settings()
    configure_logging(settings)
    return asyncio.run(run(argv, settings=settings))


if __name__ == "__main__":
    raise SystemExit(main())
