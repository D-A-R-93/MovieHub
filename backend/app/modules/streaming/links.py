from __future__ import annotations

from collections.abc import Iterable
from urllib.parse import urlsplit

_MAX_URL_LENGTH = 2048


def _normalized_hosts(hosts: Iterable[str]) -> frozenset[str]:
    return frozenset(host.strip().lower().rstrip(".") for host in hosts if host.strip())


def allowed_https_url(value: object, allowed_hosts: Iterable[str]) -> str | None:
    """Return the URL when it is a clean HTTPS URL on an allowlisted host.

    Anything else - other schemes (including ``javascript:`` and ``data:``),
    credentials, fragments, non-default ports, whitespace/control characters,
    or hosts outside the configured allowlist - returns ``None``. The caller
    must drop unvalidated URLs rather than storing or returning them.
    """

    if not isinstance(value, str):
        return None
    candidate = value.strip()
    if not candidate or len(candidate) > _MAX_URL_LENGTH:
        return None
    if any(character.isspace() or ord(character) < 0x20 for character in candidate):
        return None
    hosts = _normalized_hosts(allowed_hosts)
    if not hosts:
        return None
    try:
        parsed = urlsplit(candidate)
        port = parsed.port
    except ValueError:
        return None
    if parsed.scheme != "https":
        return None
    if parsed.username is not None or parsed.password is not None:
        return None
    hostname = (parsed.hostname or "").lower().rstrip(".")
    if hostname not in hosts:
        return None
    if port not in (None, 443):
        return None
    if parsed.fragment:
        return None
    if not parsed.path.startswith("/"):
        return None
    return candidate


def https_url(value: object) -> str | None:
    """Return a clean HTTPS URL without applying a host allowlist.

    Used only for non-navigational display assets such as provider logos,
    whose host is additionally validated by the frontend image policy.
    """

    if not isinstance(value, str):
        return None
    candidate = value.strip()
    if not candidate or len(candidate) > _MAX_URL_LENGTH:
        return None
    if any(character.isspace() or ord(character) < 0x20 for character in candidate):
        return None
    try:
        parsed = urlsplit(candidate)
        port = parsed.port
    except ValueError:
        return None
    if parsed.scheme != "https":
        return None
    if parsed.username is not None or parsed.password is not None:
        return None
    if not parsed.hostname:
        return None
    if port not in (None, 443):
        return None
    if parsed.fragment:
        return None
    return candidate


__all__ = ["allowed_https_url", "https_url"]
