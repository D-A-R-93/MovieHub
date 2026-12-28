from __future__ import annotations

from redis.asyncio import Redis

from app.core.errors import AppError
from app.modules.auth.security import hmac_sha256_hex

RATE_LIMIT_KEY_PREFIX = "mh:v1:auth:ratelimit"

_ATOMIC_COUNTER_SCRIPT = """
local current = redis.call('INCR', KEYS[1])
if current == 1 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end
local ttl = redis.call('TTL', KEYS[1])
if ttl < 0 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
    ttl = tonumber(ARGV[1])
end
return {current, ttl}
"""


class RateLimiter:
    """Fixed-window counters in Redis keyed only by keyed digests."""

    def __init__(self, redis: Redis, *, secret: str, enabled: bool = True) -> None:
        self._redis = redis
        self._secret = secret
        self._enabled = enabled

    def key_for(self, *, scope: str, subject: str) -> str:
        digest = hmac_sha256_hex(self._secret, f"ratelimit:{scope}:{subject}")
        return f"{RATE_LIMIT_KEY_PREFIX}:{scope}:{digest}"

    async def check(
        self,
        *,
        scope: str,
        subject: str,
        max_attempts: int,
        window_seconds: int,
    ) -> None:
        if not self._enabled:
            return
        key = self.key_for(scope=scope, subject=subject)
        raw = await self._redis.eval(
            _ATOMIC_COUNTER_SCRIPT,
            1,
            key,
            window_seconds,
        )
        if not isinstance(raw, (list, tuple)) or len(raw) != 2:
            raise RuntimeError("Unexpected rate limiter response from Redis")
        attempts = int(raw[0])
        ttl = int(raw[1])
        if attempts > max_attempts:
            retry_after = max(1, ttl)
            raise AppError(
                429,
                "rate_limited",
                "Too many requests. Please try again later.",
                headers={"Retry-After": str(retry_after)},
            )
