from __future__ import annotations

from app.worker.tasks import ping


def test_ping_task_returns_pong() -> None:
    assert ping.run() == {"status": "pong"}
