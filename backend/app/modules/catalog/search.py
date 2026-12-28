from __future__ import annotations

import re
import unicodedata
import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from app.modules.catalog.schemas import MediaKind

TitleSort = Literal["popularity", "rating", "release_date"]
SearchSort = Literal["relevance", "popularity", "rating", "release_date"]

# Mirrors the PostgreSQL mh_search_normalize() function in revision 0003.
_ARABIC_TRANSLATION = str.maketrans(
    {
        chr(0x064A): chr(0x06CC),  # Arabic yeh -> Persian yeh
        chr(0x0643): chr(0x06A9),  # Arabic kaf -> Persian kaf
        chr(0x0629): chr(0x0647),  # teh marbuta -> heh
        chr(0x0623): chr(0x0627),  # alef with hamza above -> alef
        chr(0x0625): chr(0x0627),  # alef with hamza below -> alef
        chr(0x0622): chr(0x0627),  # alef with madda -> alef
        chr(0x0649): chr(0x06CC),  # alef maksura -> Persian yeh
        chr(0x0626): chr(0x06CC),  # yeh with hamza -> Persian yeh
        chr(0x0671): chr(0x0627),  # alef wasla -> alef
        chr(0x0624): chr(0x0648),  # waw with hamza -> waw
        chr(0x0621): None,  # standalone hamza
    }
)
_WHITESPACE_RE = re.compile(r"\s+")


def _is_removed_mark(char: str) -> bool:
    code = ord(char)
    return (
        0x0300 <= code <= 0x036F
        or 0x064B <= code <= 0x065F
        or code == 0x0670
        or code == 0x0640
        or 0x200C <= code <= 0x200F
    )


def normalize_search_text(value: str) -> str:
    """Normalize Latin/Persian/Arabic text for search and indexing."""

    decomposed = unicodedata.normalize("NFKD", value)
    without_marks = "".join(char for char in decomposed if not _is_removed_mark(char))
    translated = without_marks.translate(_ARABIC_TRANSLATION).lower()
    return _WHITESPACE_RE.sub(" ", translated).strip()


@dataclass(frozen=True, slots=True)
class TitleFilters:
    kind: MediaKind | None = None
    genre_id: uuid.UUID | None = None
    year_from: int | None = None
    year_to: int | None = None
    min_rating: Decimal | None = None
    language: str | None = None


@dataclass(frozen=True, slots=True)
class TitleCursor:
    after_id: uuid.UUID
    after_popularity: Decimal | None = None
    after_rating: Decimal | None = None
    after_vote_count: int | None = None
    after_release_date: date | None = None
    after_rank: Decimal | None = None
