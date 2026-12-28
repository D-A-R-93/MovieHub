from __future__ import annotations

import io
import json
import urllib.error
import urllib.parse
from collections.abc import Callable
from typing import Any

import pytest

from app.integrations.provider import (
    ProviderNotFoundError,
    ProviderPayloadError,
    ProviderRequestError,
)
from app.integrations.tmdb.client import TmdbHttpClient

API_KEY = "super-secret-tmdb-key"
BASE_URL = "https://api.themoviedb.org/3"


class FakeResponse:
    def __init__(self, body: bytes) -> None:
        self._body = body

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *args: object) -> bool:
        return False


class FakeClock:
    def __init__(self, step: float = 10.0) -> None:
        self._now = 0.0
        self._step = step

    def __call__(self) -> float:
        value = self._now
        self._now += self._step
        return value


def _http_error(status: int, headers: dict[str, str] | None = None) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        f"{BASE_URL}/movie/550",
        status,
        "error",
        headers or {},
        io.BytesIO(b'{"status_message":"failure"}'),
    )


def _make_client(
    opener: Callable[..., Any],
    *,
    sleeps: list[float] | None = None,
    clock: FakeClock | None = None,
    max_retries: int = 2,
    retry_backoff_seconds: float = 0.5,
    min_request_interval_seconds: float = 0.05,
) -> TmdbHttpClient:
    recorded_sleeps = sleeps if sleeps is not None else []
    return TmdbHttpClient(
        api_key=API_KEY,
        base_url=f"{BASE_URL}/",
        timeout_seconds=2.5,
        max_retries=max_retries,
        retry_backoff_seconds=retry_backoff_seconds,
        min_request_interval_seconds=min_request_interval_seconds,
        sleep=recorded_sleeps.append,
        monotonic=clock or FakeClock(),
        opener=opener,
    )


class SequenceOpener:
    def __init__(self, actions: list[Any]) -> None:
        self._actions = list(actions)
        self.calls: list[tuple[Any, float]] = []

    def __call__(self, request: Any, timeout: float) -> Any:
        self.calls.append((request, timeout))
        action = self._actions.pop(0)
        if isinstance(action, BaseException):
            raise action
        if isinstance(action, bytes):
            return FakeResponse(action)
        return FakeResponse(json.dumps(action).encode("utf-8"))


def test_get_json_sends_api_key_in_query_and_standard_headers() -> None:
    opener = SequenceOpener([{"ok": True}])
    client = _make_client(opener)

    result = client.get_json("/movie/550", {"language": "en-US", "page": 1})

    assert result == {"ok": True}
    assert len(opener.calls) == 1
    request, timeout = opener.calls[0]
    assert timeout == 2.5
    assert request.get_method() == "GET"
    assert request.get_header("Accept") == "application/json"
    assert "MovieHub" in request.get_header("User-agent")
    parsed = urllib.parse.urlsplit(request.full_url)
    assert f"{parsed.scheme}://{parsed.netloc}{parsed.path}" == f"{BASE_URL}/movie/550"
    query = urllib.parse.parse_qs(parsed.query)
    assert query == {"language": ["en-US"], "page": ["1"], "api_key": [API_KEY]}


def test_get_json_requires_leading_slash_path() -> None:
    opener = SequenceOpener([])
    client = _make_client(opener)

    with pytest.raises(ValueError, match="must start with"):
        client.get_json("movie/550")

    assert opener.calls == []


@pytest.mark.parametrize(
    ("retry_after", "expected_delay"),
    [
        ("1.5", 1.5),
        ("120", 30.0),
        ("oops", 0.5),
        ("-5", 0.5),
    ],
)
def test_429_retries_with_capped_or_fallback_delay(
    retry_after: str,
    expected_delay: float,
) -> None:
    sleeps: list[float] = []
    opener = SequenceOpener([_http_error(429, {"Retry-After": retry_after}), {"ok": True}])
    client = _make_client(opener, sleeps=sleeps)

    assert client.get_json("/movie/550") == {"ok": True}
    assert len(opener.calls) == 2
    assert sleeps == [expected_delay]


def test_5xx_and_network_errors_retry_with_exponential_backoff() -> None:
    sleeps: list[float] = []
    opener = SequenceOpener(
        [
            _http_error(503),
            urllib.error.URLError("connection refused"),
            {"ok": True},
        ]
    )
    client = _make_client(opener, sleeps=sleeps, max_retries=2)

    assert client.get_json("/movie/550") == {"ok": True}
    assert len(opener.calls) == 3
    assert sleeps == [0.5, 1.0]


def test_exhausted_server_errors_raise_sanitized_request_error() -> None:
    sleeps: list[float] = []
    opener = SequenceOpener([_http_error(502), _http_error(503)])
    client = _make_client(opener, sleeps=sleeps, max_retries=1)

    with pytest.raises(ProviderRequestError) as excinfo:
        client.get_json("/movie/550")

    assert str(excinfo.value) == "TMDB request failed after HTTP 503."
    assert API_KEY not in str(excinfo.value)
    assert BASE_URL not in str(excinfo.value)
    assert len(opener.calls) == 2
    assert sleeps == [0.5]


def test_exhausted_network_errors_raise_sanitized_request_error() -> None:
    sleeps: list[float] = []
    opener = SequenceOpener(
        [
            urllib.error.URLError("connection refused"),
            TimeoutError("timed out"),
        ]
    )
    client = _make_client(opener, sleeps=sleeps, max_retries=1)

    with pytest.raises(ProviderRequestError) as excinfo:
        client.get_json("/movie/550")

    assert str(excinfo.value) == "TMDB request failed due to a network error (TimeoutError)."
    assert API_KEY not in str(excinfo.value)
    assert len(opener.calls) == 2
    assert sleeps == [0.5]


def test_404_raises_not_found_without_retry() -> None:
    sleeps: list[float] = []
    opener = SequenceOpener([_http_error(404), {"unexpected": True}])
    client = _make_client(opener, sleeps=sleeps)

    with pytest.raises(ProviderNotFoundError) as excinfo:
        client.get_json("/movie/999999")

    assert str(excinfo.value) == "TMDB resource was not found."
    assert len(opener.calls) == 1
    assert sleeps == []


@pytest.mark.parametrize("status", [401, 403])
def test_rejected_api_key_errors_are_sanitized_and_not_retried(status: int) -> None:
    sleeps: list[float] = []
    opener = SequenceOpener([_http_error(status), {"unexpected": True}])
    client = _make_client(opener, sleeps=sleeps)

    with pytest.raises(ProviderRequestError) as excinfo:
        client.get_json("/movie/550")

    assert str(excinfo.value) == "TMDB rejected the configured API key."
    assert API_KEY not in str(excinfo.value)
    assert len(opener.calls) == 1
    assert sleeps == []


def test_other_client_errors_are_not_retried() -> None:
    sleeps: list[float] = []
    opener = SequenceOpener([_http_error(400), {"unexpected": True}])
    client = _make_client(opener, sleeps=sleeps)

    with pytest.raises(ProviderRequestError) as excinfo:
        client.get_json("/movie/550")

    assert str(excinfo.value) == "TMDB request failed with HTTP 400."
    assert len(opener.calls) == 1
    assert sleeps == []


@pytest.mark.parametrize(
    "body",
    [
        b"not-json",
        b"[]",
        b'"text"',
        b"\xff\xfe",
    ],
)
def test_malformed_or_non_object_payload_raises_payload_error(body: bytes) -> None:
    sleeps: list[float] = []
    opener = SequenceOpener([body])
    client = _make_client(opener, sleeps=sleeps)

    with pytest.raises(ProviderPayloadError):
        client.get_json("/movie/550")

    assert len(opener.calls) == 1
    assert sleeps == []


def test_minimum_request_interval_sleeps_between_requests() -> None:
    sleeps: list[float] = []
    clock_values = iter([0.0, 0.01, 0.05])
    opener = SequenceOpener([{"first": True}, {"second": True}])
    client = TmdbHttpClient(
        api_key=API_KEY,
        base_url=BASE_URL,
        timeout_seconds=1.0,
        max_retries=0,
        retry_backoff_seconds=0.5,
        min_request_interval_seconds=0.05,
        sleep=sleeps.append,
        monotonic=lambda: next(clock_values),
        opener=opener,
    )

    assert client.get_json("/movie/1") == {"first": True}
    assert client.get_json("/movie/2") == {"second": True}
    assert sleeps == [pytest.approx(0.04)]
