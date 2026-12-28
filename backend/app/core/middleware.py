from __future__ import annotations

import re
import time
import uuid
from collections.abc import Sequence

import structlog
from fastapi.responses import JSONResponse
from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import build_error_payload

_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
logger = structlog.get_logger(__name__)


def resolve_request_id(candidate: str | None) -> str:
    if candidate and _REQUEST_ID_PATTERN.fullmatch(candidate):
        return candidate
    return uuid.uuid4().hex


def extract_hostname(host_header: str) -> str:
    host = host_header.strip().lower()
    if not host:
        return ""
    if host.startswith("["):
        closing = host.find("]")
        return host[1:closing] if closing != -1 else host
    if host.count(":") == 1:
        return host.split(":", maxsplit=1)[0]
    return host


class RequestContextMiddleware:
    """Assign a request ID, bind it to logs, and emit one structured access log."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = resolve_request_id(Headers(scope=scope).get("x-request-id"))
        state = scope.setdefault("state", {})
        state["request_id"] = request_id

        started = time.perf_counter()
        status_code = 500

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
                MutableHeaders(scope=message)["X-Request-ID"] = request_id
            await send(message)

        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)
        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            logger.info(
                "http_request",
                method=scope.get("method"),
                path=scope.get("path"),
                status_code=status_code,
                duration_ms=round((time.perf_counter() - started) * 1000, 2),
            )
            structlog.contextvars.clear_contextvars()


class AllowedHostsMiddleware:
    """Enforce ALLOWED_HOSTS while keeping the normal JSON error envelope."""

    def __init__(self, app: ASGIApp, allowed_hosts: Sequence[str]) -> None:
        self.app = app
        self.allowed_hosts = frozenset(host.strip().lower() for host in allowed_hosts)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        hostname = extract_hostname(Headers(scope=scope).get("host", ""))
        if "*" not in self.allowed_hosts and hostname not in self.allowed_hosts:
            request_id = scope.get("state", {}).get("request_id")
            response = JSONResponse(
                status_code=400,
                content=build_error_payload(
                    code="invalid_host",
                    message="Host header is not allowed.",
                    request_id=request_id,
                ),
            )
            await response(scope, receive, send)
            return

        await self.app(scope, receive, send)
