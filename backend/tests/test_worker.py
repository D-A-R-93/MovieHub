from __future__ import annotations

import pytest

from app.core.config import Settings
from app.worker import tasks as worker_tasks
from app.worker.tasks import ping, sync_tmdb_catalog


def test_ping_task_returns_pong() -> None:
    assert ping.run() == {"status": "pong"}


def test_sync_tmdb_catalog_rejects_invalid_job_type() -> None:
    with pytest.raises(ValueError, match="Unsupported catalog sync job type"):
        sync_tmdb_catalog.run("bogus")


def test_sync_tmdb_catalog_dispatches_valid_job_type(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    async def fake_run(settings: Settings, job_type: str) -> dict[str, object]:
        captured["job_type"] = job_type
        return {"status": "succeeded", "job_type": job_type}

    monkeypatch.setattr(worker_tasks, "_run_catalog_sync", fake_run)
    result = sync_tmdb_catalog.run("refresh")

    assert result == {"status": "succeeded", "job_type": "refresh"}
    assert captured["job_type"] == "refresh"
