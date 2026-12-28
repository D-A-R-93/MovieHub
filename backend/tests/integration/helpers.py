from __future__ import annotations

import asyncio
import uuid
from collections.abc import Coroutine
from typing import Any

import httpx
from fastapi.testclient import TestClient
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

DEFAULT_PASSWORD = "CorrectHorse9!"


def run_async[T](coro: Coroutine[Any, Any, T]) -> T:
    return asyncio.run(coro)


def csrf_headers(token: str, extra: dict[str, str] | None = None) -> dict[str, str]:
    headers = {"X-CSRF-Token": token}
    if extra:
        headers.update(extra)
    return headers


def fetch_csrf(client: TestClient, headers: dict[str, str] | None = None) -> str:
    response = client.get("/api/v1/auth/csrf", headers=headers or {})
    assert response.status_code == 200, response.text
    token = str(response.json()["csrf_token"])
    assert response.cookies.get("mh_csrf") == token
    return token


def register_user(
    client: TestClient,
    *,
    username: str = "alice",
    email: str = "alice@example.com",
    password: str = DEFAULT_PASSWORD,
    display_name: str | None = None,
    locale: str | None = None,
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    token = fetch_csrf(client, headers)
    payload: dict[str, Any] = {
        "username": username,
        "email": email,
        "password": password,
    }
    if display_name is not None:
        payload["display_name"] = display_name
    if locale is not None:
        payload["locale"] = locale
    response: httpx.Response = client.post(
        "/api/v1/auth/register",
        json=payload,
        headers=csrf_headers(token, headers),
    )
    return response


def login_user(
    client: TestClient,
    *,
    identifier: str,
    password: str,
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    token = fetch_csrf(client, headers)
    response: httpx.Response = client.post(
        "/api/v1/auth/login",
        json={"identifier": identifier, "password": password},
        headers=csrf_headers(token, headers),
    )
    return response


def auth_tokens(response: httpx.Response) -> tuple[str, str, str]:
    access = response.cookies.get("mh_access")
    refresh = response.cookies.get("mh_refresh")
    csrf = response.cookies.get("mh_csrf")
    assert access and refresh and csrf, response.headers.get_list("set-cookie")
    return access, refresh, csrf


def set_cookie_headers(response: httpx.Response) -> list[str]:
    return response.headers.get_list("set-cookie")


async def _fetch_all(database_url: str, sql: str, params: dict[str, Any]) -> list[dict[str, Any]]:
    engine = create_async_engine(database_url, poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            result = await connection.execute(text(sql), params)
            return [
                {
                    key: str(value) if isinstance(value, uuid.UUID) else value
                    for key, value in row._mapping.items()
                }
                for row in result
            ]
    finally:
        await engine.dispose()


def fetch_all(
    database_url: str,
    sql: str,
    params: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    return run_async(_fetch_all(database_url, sql, params or {}))


async def _execute_sql(database_url: str, sql: str, params: dict[str, Any]) -> None:
    engine = create_async_engine(database_url, poolclass=NullPool)
    try:
        async with engine.begin() as connection:
            await connection.execute(text(sql), params)
    finally:
        await engine.dispose()


def execute_sql(
    database_url: str,
    sql: str,
    params: dict[str, Any] | None = None,
) -> None:
    run_async(_execute_sql(database_url, sql, params or {}))


async def _redis_scan(redis_url: str, pattern: str) -> list[tuple[str, int]]:
    redis = Redis.from_url(redis_url, decode_responses=True)
    try:
        keys = [key async for key in redis.scan_iter(match=pattern)]
        result: list[tuple[str, int]] = []
        for key in keys:
            ttl = await redis.ttl(key)
            result.append((str(key), int(ttl)))
        return result
    finally:
        await redis.aclose()


def redis_keys_with_ttl(redis_url: str, pattern: str) -> list[tuple[str, int]]:
    return run_async(_redis_scan(redis_url, pattern))
