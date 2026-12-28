from __future__ import annotations

import uuid
from datetime import date
from typing import Any

import pytest

from app.core.errors import AppError
from app.modules.catalog import pagination
from app.modules.catalog.search import normalize_search_text


def test_normalize_search_text_handles_persian_arabic_and_diacritics() -> None:
    # Arabic yeh + Persian diacritics normalize to the Persian spelling.
    assert normalize_search_text("  هُوش مصنوعي  ") == ("هوش مصنوعی")
    # Arabic kaf/teh marbuta/yeh and hamza variants map to Persian forms.
    assert normalize_search_text("كيف الحالة") == ("کیف الحاله")
    assert normalize_search_text("أإآىئٱؤء") == ("اااییاو")
    # ZWNJ and tatweel are removed without splitting words.
    assert normalize_search_text("مشت‌زنی") == ("مشتزنی")
    assert normalize_search_text("مـشت") == "مشت"
    # Latin diacritics are removed by NFKD and combining marks stripped.
    assert normalize_search_text("Amélie") == "amelie"
    assert normalize_search_text("AMÉLIE") == "amelie"
    assert normalize_search_text("  A \t\n  B  ") == "a b"
    assert normalize_search_text("   ") == ""
    assert normalize_search_text("‌‏") == ""


def test_cursor_fingerprint_is_deterministic_and_context_sensitive() -> None:
    base = {"kind": "movie", "genre": "drama", "sort": "popularity"}
    fingerprint = pagination.cursor_fingerprint(base)
    assert len(fingerprint) == 16
    assert fingerprint == pagination.cursor_fingerprint(
        {"sort": "popularity", "genre": "drama", "kind": "movie"}
    )
    assert fingerprint != pagination.cursor_fingerprint({**base, "sort": "rating"})
    assert fingerprint != pagination.cursor_fingerprint({**base, "genre": None})
    assert fingerprint != pagination.cursor_fingerprint({**base, "locale": "fa"})


def test_verify_cursor_fingerprint_rejects_missing_or_mismatched_values() -> None:
    expected = pagination.cursor_fingerprint({"scope": "search/titles", "q": "star"})
    pagination.verify_cursor_fingerprint({"f": expected}, expected)

    wrong = expected[:-1] + ("0" if expected[-1] != "0" else "1")
    for payload in (
        {},
        {"v": 1},
        {"f": wrong},
        {"f": 123},
        {"f": None},
        {"f": expected.upper()},
    ):
        with pytest.raises(AppError) as exc_info:
            pagination.verify_cursor_fingerprint(payload, expected)
        assert exc_info.value.status_code == 400
        assert exc_info.value.code == "invalid_cursor"


def test_cursor_date_parses_strict_iso_dates_and_nulls() -> None:
    assert pagination.cursor_date({"d": "2020-02-03"}, "d") == date(2020, 2, 3)
    assert pagination.cursor_date({"d": None}, "d") is None

    for bad_payload in (
        {},
        {"d": "2020-2-3"},
        {"d": "2020-02-03T00:00:00"},
        {"d": "not-a-date"},
        {"d": "2020-02-30"},
        {"d": ""},
        {"d": 20200203},
    ):
        with pytest.raises(AppError) as exc_info:
            pagination.cursor_date(bad_payload, "d")
        assert exc_info.value.code == "invalid_cursor"


def test_cursor_decimal_rejects_non_finite_values() -> None:
    for value in ("NaN", "Infinity", "-Infinity", "sNaN"):
        with pytest.raises(AppError) as exc_info:
            pagination.cursor_decimal({"x": value}, "x")
        assert exc_info.value.code == "invalid_cursor"


def test_cursor_helpers_validate_shape() -> None:
    identifier = uuid.uuid4()
    payload = pagination.decode_cursor(pagination.encode_cursor({"id": str(identifier), "n": 3}))
    assert pagination.cursor_uuid(payload, "id") == identifier
    assert pagination.cursor_int(payload, "n") == 3

    bad_payloads: list[dict[str, Any]] = [
        {"n": True},
        {"n": "3"},
        {"n": 3.0},
    ]
    for bad in bad_payloads:
        with pytest.raises(AppError):
            pagination.cursor_int(bad, "n")
    for bad in ({"id": "not-a-uuid"}, {"id": None}, {"id": 12}):
        with pytest.raises(AppError):
            pagination.cursor_uuid(bad, "id")
    for bad in ({"x": ""}, {"x": 1}, {"x": "a" * 192}):
        with pytest.raises(AppError):
            pagination.cursor_str(bad, "x")
