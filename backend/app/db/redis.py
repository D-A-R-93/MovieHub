from __future__ import annotations

from redis.asyncio import Redis

from app.core.config import Settings


def create_redis_client(settings: Settings) -> Redis:
    """Create an async Redis client without opening a connection."""

    return Redis.from_url(
        settings.redis_url,
        encoding="utf-8",
        decode_responses=True,
        socket_connect_timeout=settings.redis_connect_timeout_seconds,
        socket_timeout=settings.readiness_timeout_seconds + 0.5,
        health_check_interval=30,
    )


async def check_redis(client: Redis) -> None:
    if not await client.ping():
        raise RuntimeError("Redis PING did not return a truthy response")
