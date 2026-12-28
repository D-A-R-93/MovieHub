from __future__ import annotations

import base64
import binascii
import json
import uuid
from decimal import Decimal, InvalidOperation
from typing import Any

from app.core.errors import AppError

_MAX_CURSOR_LENGTH = 512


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
