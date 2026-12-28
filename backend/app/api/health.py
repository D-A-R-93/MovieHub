from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel

from app.api.dependencies import get_readiness_service
from app.services.readiness import CheckStatus, ReadinessService, ReadinessStatus

router = APIRouter(tags=["health"])


class LivenessResponse(BaseModel):
    status: Literal["ok"] = "ok"


class ReadinessResponse(BaseModel):
    status: ReadinessStatus
    checks: dict[str, CheckStatus]


@router.get(
    "/health/live",
    response_model=LivenessResponse,
    summary="Process liveness",
)
async def liveness(response: Response) -> LivenessResponse:
    response.headers["Cache-Control"] = "no-store"
    return LivenessResponse()


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ReadinessResponse,
            "description": "At least one required dependency is unavailable",
        }
    },
    summary="Dependency readiness",
)
async def readiness(
    response: Response,
    service: Annotated[ReadinessService, Depends(get_readiness_service)],
) -> ReadinessResponse:
    result = await service.check()
    response.headers["Cache-Control"] = "no-store"
    if not result.is_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadinessResponse(status=result.status, checks=result.checks)
