from __future__ import annotations

import asyncio
from typing import Any, cast

from app.core.config import Settings, get_settings
from app.db.engine import create_database_engine
from app.db.session import create_session_factory
from app.modules.catalog.sync import JobType, run_catalog_sync
from app.worker.celery_app import celery_app

# Persistent tasks must create their own engine/session inside the task instead
# of reusing a module-level async resource across Celery worker processes.

_ALLOWED_JOB_TYPES = frozenset({"full", "incremental", "refresh"})


@celery_app.task(name="system.ping")  # type: ignore[untyped-decorator]
def ping() -> dict[str, str]:
    return {"status": "pong"}


async def _run_catalog_sync(settings: Settings, job_type: JobType) -> dict[str, Any]:
    engine = create_database_engine(settings)
    factory = create_session_factory(engine)
    try:
        async with factory() as session:
            return await run_catalog_sync(session, settings, job_type)
    finally:
        await engine.dispose()


@celery_app.task(name="catalog.sync_tmdb")  # type: ignore[untyped-decorator]
def sync_tmdb_catalog(job_type: str = "incremental") -> dict[str, Any]:
    if job_type not in _ALLOWED_JOB_TYPES:
        raise ValueError(f"Unsupported catalog sync job type: {job_type}")
    return asyncio.run(_run_catalog_sync(get_settings(), cast(JobType, job_type)))
