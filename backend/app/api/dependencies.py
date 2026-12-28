from __future__ import annotations

from fastapi import Request

from app.services.readiness import ReadinessService


def get_readiness_service(request: Request) -> ReadinessService:
    service: ReadinessService = request.app.state.readiness
    return service
