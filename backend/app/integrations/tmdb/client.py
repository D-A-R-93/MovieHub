from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from typing import Any

from app.integrations.provider import (
    ProviderNotFoundError,
    ProviderPayloadError,
    ProviderRequestError,
)

_REQUEST_ACCEPT = "application/json"
_USER_AGENT = "MovieHub/0.1 (+https://github.com/D-A-R-93/MovieHub)"
_MAX_RETRY_AFTER_SECONDS = 30.0


class TmdbHttpClient:
    """Small JSON HTTP client for TMDB using only the Python standard library.

    The API key is sent only in the server-side request query string and is
    never included in exception messages, logs, or returned data.
    """

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        timeout_seconds: float,
        max_retries: int,
        retry_backoff_seconds: float,
        min_request_interval_seconds: float,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
        opener: Callable[..., Any] = urllib.request.urlopen,
    ) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._max_retries = max_retries
        self._retry_backoff_seconds = retry_backoff_seconds
        self._min_request_interval_seconds = min_request_interval_seconds
        self._sleep = sleep
        self._monotonic = monotonic
        self._opener = opener
        self._last_request_at: float | None = None
        self._rate_lock = threading.Lock()

    def get_json(self, path: str, params: Mapping[str, str | int] | None = None) -> dict[str, Any]:
        if not path.startswith("/"):
            raise ValueError("TMDB request path must start with '/'")
        query: dict[str, str | int] = dict(params or {})
        query["api_key"] = self._api_key
        request_url = f"{self._base_url}{path}?{urllib.parse.urlencode(query)}"
        request = urllib.request.Request(
            request_url,
            headers={"Accept": _REQUEST_ACCEPT, "User-Agent": _USER_AGENT},
            method="GET",
        )

        last_error: ProviderRequestError | None = None
        for attempt in range(self._max_retries + 1):
            self._wait_for_rate_slot()
            try:
                with self._opener(request, timeout=self._timeout_seconds) as response:
                    raw_body: bytes = response.read()
            except urllib.error.HTTPError as exc:
                status = int(exc.code)
                exc.close()
                if status == 404:
                    raise ProviderNotFoundError("TMDB resource was not found.") from None
                if status in {401, 403}:
                    raise ProviderRequestError("TMDB rejected the configured API key.") from None
                if status == 429 or status >= 500:
                    last_error = ProviderRequestError(f"TMDB request failed after HTTP {status}.")
                    if attempt < self._max_retries:
                        delay = self._retry_delay(attempt, exc.headers.get("Retry-After"))
                        self._sleep(delay)
                        continue
                    raise last_error from None
                raise ProviderRequestError(f"TMDB request failed with HTTP {status}.") from None
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last_error = ProviderRequestError(
                    f"TMDB request failed due to a network error ({type(exc).__name__})."
                )
                if attempt < self._max_retries:
                    self._sleep(self._retry_delay(attempt, None))
                    continue
                raise last_error from None

            try:
                decoded = json.loads(raw_body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ProviderPayloadError("TMDB returned an unreadable response.") from exc
            if not isinstance(decoded, dict):
                raise ProviderPayloadError("TMDB returned a non-object response.")
            return decoded

        # Defensive: the loop either returns or raises above.
        raise last_error or ProviderRequestError("TMDB request failed.")

    def _wait_for_rate_slot(self) -> None:
        with self._rate_lock:
            now = self._monotonic()
            wait = 0.0
            if self._last_request_at is not None:
                wait = max(0.0, self._min_request_interval_seconds - (now - self._last_request_at))
            if wait > 0:
                self._sleep(wait)
            self._last_request_at = now + wait

    def _retry_delay(self, attempt: int, retry_after: str | None) -> float:
        if retry_after is not None:
            try:
                parsed = float(retry_after)
            except ValueError:
                parsed = -1.0
            if parsed >= 0:
                return float(min(parsed, _MAX_RETRY_AFTER_SECONDS))
        return float(self._retry_backoff_seconds) * (2.0**attempt)
