from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import re
import uuid
from collections.abc import Mapping
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from app.core.errors import AppError

_MAX_CURSOR_LENGTH = 512
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _invalid_cursor() -> AppError:
    return AppError(400, "invalid_cursor", "Invalid pagination cursor.")


def encode_cursor(payload: dict[str, Any]) -> str:
    body = {"v": 1, **payload}
    raw = json.dumps(body, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_cursor(cursor: str) -> dict[str, Any]:
    if not cursor or len(cursor) > _MAX_CURSOR_LENGTH:
        raise _invalid_cursor()
    padding = "=" * (-len(cursor) % 4)
    try:
        raw = base64.b64decode(
            (cursor + padding).encode("ascii"),
            altchars=b"-_",
            validate=True,
        )
    except (UnicodeEncodeError, binascii.Error, ValueError) as exc:
        raise _invalid_cursor() from exc
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise _invalid_cursor() from exc
    if not isinstance(payload, dict):
        raise _invalid_cursor()
    version = payload.get("v")
    if type(version) is not int or version != 1:
        raise _invalid_cursor()
    return payload


def cursor_str(payload: dict[str, Any], key: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value or len(value) > 191:
        raise _invalid_cursor()
    return value


def cursor_int(payload: dict[str, Any], key: str) -> int:
    value = payload.get(key)
    if type(value) is not int:
        raise _invalid_cursor()
    return value


def cursor_decimal(payload: dict[str, Any], key: str) -> Decimal:
    value = cursor_str(payload, key)
    try:
        parsed = Decimal(value)
    except InvalidOperation as exc:
        raise _invalid_cursor() from exc
    if not parsed.is_finite():
        raise _invalid_cursor()
    return parsed


def cursor_uuid(payload: dict[str, Any], key: str) -> uuid.UUID:
    value = cursor_str(payload, key)
    try:
        return uuid.UUID(value)
    except ValueError as exc:
        raise _invalid_cursor() from exc


def cursor_date(payload: dict[str, Any], key: str) -> date | None:
    if key not in payload:
        raise _invalid_cursor()
    value = payload[key]
    if value is None:
        return None
    if not isinstance(value, str) or _ISO_DATE_RE.fullmatch(value) is None:
        raise _invalid_cursor()
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise _invalid_cursor() from exc


def cursor_fingerprint(context: Mapping[str, Any]) -> str:
    """Bind a cursor to the request parameters that produced its ordering."""

    raw = json.dumps(
        context,
        separators=(",", ":"),
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def verify_cursor_fingerprint(payload: dict[str, Any], expected: str) -> None:
    value = payload.get("f")
    if not isinstance(value, str) or not hmac.compare_digest(value, expected):
        raise _invalid_cursor()
