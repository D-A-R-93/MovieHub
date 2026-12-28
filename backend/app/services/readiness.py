from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum

import structlog

logger = structlog.get_logger(__name__)

ReadinessCheck = Callable[[], Awaitable[object]]


class CheckStatus(StrEnum):
    OK = "ok"
    UNAVAILABLE = "unavailable"


class ReadinessStatus(StrEnum):
    READY = "ready"
    NOT_READY = "not_ready"


@dataclass(frozen=True, slots=True)
class ReadinessResult:
    status: ReadinessStatus
    checks: dict[str, CheckStatus]

    @property
    def is_ready(self) -> bool:
        return self.status is ReadinessStatus.READY


@dataclass(frozen=True, slots=True)
class ReadinessService:
    checks: Mapping[str, ReadinessCheck]
    timeout_seconds: float = 1.5

    async def _run_check(self, name: str, check: ReadinessCheck) -> CheckStatus:
        try:
            await asyncio.wait_for(check(), timeout=self.timeout_seconds)
        except TimeoutError:
            logger.warning(
                "readiness_check_timeout",
                component=name,
                timeout_seconds=self.timeout_seconds,
            )
            return CheckStatus.UNAVAILABLE
        except Exception as exc:
            logger.warning(
                "readiness_check_failed",
                component=name,
                error_type=type(exc).__name__,
            )
            return CheckStatus.UNAVAILABLE
        return CheckStatus.OK

    async def check(self) -> ReadinessResult:
        names = list(self.checks)
        statuses = await asyncio.gather(
            *(self._run_check(name, self.checks[name]) for name in names)
        )
        checks = dict(zip(names, statuses, strict=True))
        ready = all(status is CheckStatus.OK for status in statuses)
        return ReadinessResult(
            status=ReadinessStatus.READY if ready else ReadinessStatus.NOT_READY,
            checks=checks,
        )
