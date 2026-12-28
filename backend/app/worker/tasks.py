from __future__ import annotations

from app.worker.celery_app import celery_app

# Phase 1 has no database-backed tasks. Future tasks must create their own engine/session
# inside the task instead of reusing a module-level async resource.


@celery_app.task(name="system.ping")  # type: ignore[untyped-decorator]
def ping() -> dict[str, str]:
    return {"status": "pong"}
