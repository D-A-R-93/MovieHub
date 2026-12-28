from __future__ import annotations

import base64
import json
import uuid
from datetime import timedelta
from typing import Any

import jwt
import pytest
from fastapi import Response
from pydantic import ValidationError

from app.core.config import Settings
from app.core.time import utcnow
from app.modules.auth.cookies import (
    ACCESS_COOKIE_NAME,
    CSRF_COOKIE_NAME,
    REFRESH_COOKIE_NAME,
    clear_auth_cookies,
    set_auth_cookies,
)
from app.modules.auth.security import (
    JWT_ALGORITHM,
    JWT_AUDIENCE,
    JWT_ISSUER,
    InvalidAccessTokenError,
    create_access_token,
    csrf_tokens_match,
    decode_access_token,
    generate_csrf_token,
    generate_opaque_token,
    hash_ip_address,
    hash_password,
    hash_token,
    needs_rehash,
    verify_dummy_password,
    verify_password,
)

_TEST_SECRET = "unit-test-jwt-secret-0123456789abcdef"


def _set_cookie_values(response: Response) -> list[str]:
    raw_headers = response.raw_headers
    return [value.decode("latin-1") for name, value in raw_headers if name.lower() == b"set-cookie"]


def test_password_hash_uses_argon2id_and_verifies() -> None:
    password_hash = hash_password("CorrectHorse9!")

    assert password_hash.startswith("$argon2id$")
    assert "CorrectHorse9!" not in password_hash
    assert verify_password(password_hash, "CorrectHorse9!") is True
    assert verify_password(password_hash, "WrongHorse9!") is False
    assert needs_rehash(password_hash) is False


def test_password_hashes_are_salted_and_invalid_input_does_not_raise() -> None:
    first = hash_password("CorrectHorse9!")
    second = hash_password("CorrectHorse9!")

    assert first != second
    assert verify_password("not-a-hash", "CorrectHorse9!") is False
    assert needs_rehash("not-a-hash") is True
    verify_dummy_password("anything")


def test_opaque_tokens_are_unique_and_hashed_as_sha256_hex() -> None:
    first = generate_opaque_token()
    second = generate_opaque_token()

    assert first != second
    digest = hash_token(first)
    assert len(digest) == 64
    assert digest == hash_token(first)
    assert int(digest, 16) >= 0
    assert first not in digest


def test_csrf_tokens_compare_without_leaking() -> None:
    token = generate_csrf_token()

    assert csrf_tokens_match(token, token) is True
    assert csrf_tokens_match(token, token + "x") is False
    assert csrf_tokens_match(None, token) is False
    assert csrf_tokens_match(token, "") is False


def test_ip_hash_is_keyed_hex_and_not_raw_address() -> None:
    first = hash_ip_address(_TEST_SECRET, "203.0.113.10")
    second = hash_ip_address(_TEST_SECRET, "203.0.113.10")
    other = hash_ip_address(_TEST_SECRET, "203.0.113.11")
    other_key = hash_ip_address("different-secret-0123456789abcdefgh", "203.0.113.10")

    assert first == second
    assert first != other
    assert first != other_key
    assert len(first) == 64
    assert "203.0.113.10" not in first


def test_access_token_round_trip_and_claims() -> None:
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    now = utcnow()

    token, expires_at = create_access_token(
        user_id=user_id,
        session_id=session_id,
        secret=_TEST_SECRET,
        ttl_seconds=900,
        now=now,
    )
    claims = decode_access_token(token, secret=_TEST_SECRET)

    assert claims.user_id == user_id
    assert claims.session_id == session_id
    assert expires_at == now + timedelta(seconds=900)
    assert claims.expires_at == expires_at.replace(microsecond=0)
    header = jwt.get_unverified_header(token)
    assert header["alg"] == JWT_ALGORITHM


def _encode_claims(payload: dict[str, Any], secret: str = _TEST_SECRET) -> str:
    return jwt.encode(payload, secret, algorithm=JWT_ALGORITHM)


def _valid_claims(now: int | None = None) -> dict[str, Any]:
    issued_at = now if now is not None else int(utcnow().timestamp())
    return {
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
        "sub": str(uuid.uuid4()),
        "sid": str(uuid.uuid4()),
        "type": "access",
        "iat": issued_at,
        "exp": issued_at + 900,
    }


def test_expired_access_token_is_rejected() -> None:
    past = int((utcnow() - timedelta(hours=1)).timestamp())
    token = _encode_claims(_valid_claims(past))

    with pytest.raises(InvalidAccessTokenError):
        decode_access_token(token, secret=_TEST_SECRET)


def test_access_token_with_wrong_type_is_rejected() -> None:
    payload = _valid_claims()
    payload["type"] = "refresh"
    token = _encode_claims(payload)

    with pytest.raises(InvalidAccessTokenError):
        decode_access_token(token, secret=_TEST_SECRET)


@pytest.mark.parametrize(
    "mutator",
    [
        lambda payload: payload.update({"aud": "other-api"}),
        lambda payload: payload.update({"iss": "someone-else"}),
        lambda payload: payload.pop("sid"),
        lambda payload: payload.update({"sub": "not-a-uuid"}),
        lambda payload: payload.update({"sid": "not-a-uuid"}),
    ],
)
def test_access_token_rejects_invalid_claims(mutator: Any) -> None:
    payload = _valid_claims()
    mutator(payload)
    token = _encode_claims(payload)

    with pytest.raises(InvalidAccessTokenError):
        decode_access_token(token, secret=_TEST_SECRET)


def test_tampered_and_wrongly_signed_access_tokens_are_rejected() -> None:
    token, _ = create_access_token(
        user_id=uuid.uuid4(),
        session_id=uuid.uuid4(),
        secret=_TEST_SECRET,
        ttl_seconds=900,
    )
    header_b64, payload_b64, signature_b64 = token.split(".")
    payload = json.loads(base64.urlsafe_b64decode(payload_b64 + "=="))
    payload["sub"] = str(uuid.uuid4())
    forged_payload = (
        base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
        .rstrip(b"=")
        .decode("ascii")
    )
    forged = ".".join([header_b64, forged_payload, signature_b64])
    wrong_key_token = _encode_claims(_valid_claims(), secret="another-secret-0123456789abcdefghij")

    with pytest.raises(InvalidAccessTokenError):
        decode_access_token(forged, secret=_TEST_SECRET)
    with pytest.raises(InvalidAccessTokenError):
        decode_access_token(wrong_key_token, secret=_TEST_SECRET)
    with pytest.raises(InvalidAccessTokenError):
        decode_access_token("not-a-jwt", secret=_TEST_SECRET)


def test_set_auth_cookies_hardens_flags_for_test_and_production(
    valid_settings_kwargs: dict[str, Any],
) -> None:
    test_settings = Settings(**valid_settings_kwargs)
    production_settings = Settings(**{**valid_settings_kwargs, "app_env": "production"})

    test_response = Response()
    set_auth_cookies(
        test_response,
        access_token="access-value",
        refresh_token="refresh-value",
        csrf_token="csrf-value",
        settings=test_settings,
    )
    production_response = Response()
    set_auth_cookies(
        production_response,
        access_token="access-value",
        refresh_token="refresh-value",
        csrf_token="csrf-value",
        settings=production_settings,
    )

    test_cookies = _set_cookie_values(test_response)
    access_cookie = next(c for c in test_cookies if c.startswith(f"{ACCESS_COOKIE_NAME}="))
    refresh_cookie = next(c for c in test_cookies if c.startswith(f"{REFRESH_COOKIE_NAME}="))
    csrf_cookie = next(c for c in test_cookies if c.startswith(f"{CSRF_COOKIE_NAME}="))

    assert "HttpOnly" in access_cookie
    assert "Path=/" in access_cookie
    assert "SameSite=lax" in access_cookie
    assert "Secure" not in access_cookie
    assert "HttpOnly" in refresh_cookie
    assert "Path=/api/v1/auth" in refresh_cookie
    assert "Secure" not in refresh_cookie
    assert "HttpOnly" not in csrf_cookie
    assert "Path=/" in csrf_cookie

    production_cookies = _set_cookie_values(production_response)
    assert len(production_cookies) == 3
    assert all("Secure" in cookie for cookie in production_cookies)
    assert all("SameSite=lax" in cookie for cookie in production_cookies)


def test_clear_auth_cookies_expires_all_three_cookies(
    valid_settings_kwargs: dict[str, Any],
) -> None:
    response = Response()
    clear_auth_cookies(response, Settings(**valid_settings_kwargs))

    cookies = _set_cookie_values(response)
    assert len(cookies) == 3
    assert all("Max-Age=0" in cookie for cookie in cookies)
    assert any(cookie.startswith(f'{ACCESS_COOKIE_NAME}=""') for cookie in cookies)
    assert any(
        cookie.startswith(f'{REFRESH_COOKIE_NAME}=""') and "Path=/api/v1/auth" in cookie
        for cookie in cookies
    )
    assert any(cookie.startswith(f'{CSRF_COOKIE_NAME}=""') for cookie in cookies)


def test_schema_normalization_and_validation() -> None:
    from app.modules.users.schemas import (
        PreferencesUpdateRequest,
        ProfileUpdateRequest,
        RegisterRequest,
    )

    register = RegisterRequest(
        username="  Alice_01  ",
        email="  Alice@Example.COM ",
        password="CorrectHorse9!",
        display_name="  Alice  ",
    )
    assert register.username == "alice_01"
    assert register.email == "alice@example.com"
    assert register.display_name == "Alice"
    assert register.locale == "fa"

    with pytest.raises(ValidationError):
        RegisterRequest(username="ab", email="a@example.com", password="CorrectHorse9!")
    with pytest.raises(ValidationError):
        RegisterRequest(username="bad-name", email="a@example.com", password="CorrectHorse9!")
    with pytest.raises(ValidationError):
        RegisterRequest(username="alice", email="not-an-email", password="CorrectHorse9!")
    with pytest.raises(ValidationError):
        RegisterRequest(username="alice", email="a@example.com", password="short")
    with pytest.raises(ValidationError):
        RegisterRequest(username="alice", email="a@example.com", password="        ")

    profile = ProfileUpdateRequest(
        display_name="  Alice  ",
        bio=None,
        avatar_url=" https://cdn.example.com/a.png ",
        profile_visibility="private",
    )
    assert profile.display_name == "Alice"
    assert profile.avatar_url == "https://cdn.example.com/a.png"
    assert profile.profile_visibility == "private"

    invalid_profiles: list[dict[str, Any]] = [
        {"display_name": None},
        {"display_name": "   "},
        {"locale": None},
        {"profile_visibility": None},
        {"avatar_url": "javascript:alert(1)"},
        {"avatar_url": "ftp://example.com/a.png"},
        {"banner_url": "https://example.com/" + "a" * 2048},
        {"locale": "de"},
        {"profile_visibility": "friends"},
        {"unknown_field": "value"},
    ]
    for invalid_profile in invalid_profiles:
        with pytest.raises(ValidationError):
            ProfileUpdateRequest(**invalid_profile)

    preferences = PreferencesUpdateRequest(
        preferred_region="ir",
        preferred_locale="en",
        spoiler_level="strict",
        autoplay_trailers=True,
    )
    assert preferences.preferred_region == "IR"
    cleared = PreferencesUpdateRequest(preferred_region=None)
    assert cleared.preferred_region is None
    assert "preferred_region" in cleared.model_fields_set

    invalid_preferences: list[dict[str, Any]] = [
        {"preferred_region": "USA"},
        {"preferred_region": "12"},
        {"preferred_locale": None},
        {"spoiler_level": None},
        {"autoplay_trailers": None},
        {"reduced_motion": None},
        {"recommendation_enabled": None},
        {"spoiler_level": "always"},
        {"preferred_locale": "de"},
        {"unknown_field": True},
    ]
    for invalid_preference in invalid_preferences:
        with pytest.raises(ValidationError):
            PreferencesUpdateRequest(**invalid_preference)
