from __future__ import annotations

import re
import unicodedata

_ASCII_ALNUM = re.compile(r"[^a-z0-9]+")
_DIACRITIC_MARKS = re.compile(r"[\u0300-\u036f]")


def slugify(value: str, *, max_length: int = 120) -> str:
    """Create a lowercase ASCII slug suitable for stable public URLs."""

    normalized = unicodedata.normalize("NFKD", value)
    stripped = _DIACRITIC_MARKS.sub("", normalized).lower()
    compact = _ASCII_ALNUM.sub("-", stripped).strip("-")
    if len(compact) > max_length:
        compact = compact[:max_length].rstrip("-")
    return compact


def title_slug(
    *,
    original_title: str,
    media_type: str,
    external_id: str,
) -> str:
    """Return a deterministic, collision-resistant title slug.

    TMDB movie and series identifiers live in separate ID spaces, so the media
    marker is included to keep slugs unique across kinds. Stable on updates
    because it depends only on the provider identifier and original title.
    """

    media_marker = "movie" if media_type == "movie" else "tv"
    suffix = f"-{media_marker}-{external_id}"
    base_budget = 160 - len(suffix)
    base = slugify(original_title, max_length=max(base_budget, 1)) or "title"
    return f"{base}{suffix}"


def person_slug(external_id: str) -> str:
    return f"tmdb-person-{external_id}"


def genre_slug(name: str, *, external_id: str) -> str:
    return slugify(name, max_length=60) or f"tmdb-genre-{external_id}"
