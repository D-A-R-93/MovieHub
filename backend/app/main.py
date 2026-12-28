from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.health import router as health_router
from app.api.v1.router import router as api_v1_router
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import (
    AllowedHostsMiddleware,
    RequestContextMiddleware,
)
from app.db.engine import check_database, create_database_engine
from app.db.redis import check_redis, create_redis_client
from app.db.session import create_session_factory
from app.services.readiness import ReadinessService


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = app.state.settings
    engine = create_database_engine(settings)
    redis_client = create_redis_client(settings)

    async def database_check() -> None:
        await check_database(engine)

    async def redis_check() -> None:
        await check_redis(redis_client)

    app.state.engine = engine
    app.state.session_factory = create_session_factory(engine)
    app.state.redis = redis_client
    app.state.readiness = ReadinessService(
        checks={"database": database_check, "redis": redis_check},
        timeout_seconds=settings.readiness_timeout_seconds,
    )
    try:
        yield
    finally:
        await redis_client.aclose()
        await engine.dispose()


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build a configured application instance without performing I/O."""

    resolved_settings = settings or get_settings()
    configure_logging(resolved_settings)

    app = FastAPI(
        title=resolved_settings.app_name,
        version=resolved_settings.app_version,
        docs_url="/api/docs" if resolved_settings.docs_enabled else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if resolved_settings.docs_enabled else None,
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings

    register_exception_handlers(app)

    # Middleware is outermost in reverse registration order. RequestContext must wrap
    # host validation, CORS, and all responses so request IDs reach every path.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID", "X-CSRF-Token"],
    )
    app.add_middleware(
        AllowedHostsMiddleware,
        allowed_hosts=resolved_settings.allowed_hosts,
    )
    app.add_middleware(RequestContextMiddleware)

    app.include_router(health_router)
    app.include_router(api_v1_router, prefix=resolved_settings.api_v1_prefix)
    return app
