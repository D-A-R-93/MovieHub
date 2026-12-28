"""Add catalog search normalization function and full-text/trigram indexes.

Revision ID: 0003_search_indexes
Revises: 0002_catalog
Create Date: 2026-12-28
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_search_indexes"
down_revision: str | None = "0002_catalog"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NORMALIZE_FUNCTION_SQL = r"""
CREATE OR REPLACE FUNCTION mh_search_normalize(value text)
RETURNS text
LANGUAGE sql
IMMUTABLE
STRICT
PARALLEL SAFE
AS $function$
  SELECT btrim(
    regexp_replace(
      lower(
        translate(
          regexp_replace(
            normalize(value, NFKD),
            U&'[\0300-\036f\064b-\065f\0670\0640\200c-\200f]',
            '',
            'g'
          ),
          U&'يكةأإآىئٱؤء',
          U&'یکهاااییاو'
        )
      ),
      '[[:space:]]+',
      ' ',
      'g'
    )
  )
$function$
"""

_SEARCH_INDEXES: tuple[str, ...] = (
    "ix_titles__original_title_fts",
    "ix_titles__original_title_trgm",
    "ix_title_translations__title_fts",
    "ix_title_translations__overview_fts",
    "ix_title_translations__title_trgm",
    "ix_people__original_name_fts",
    "ix_people__original_name_trgm",
    "ix_person_translations__name_fts",
    "ix_person_translations__name_trgm",
)


def upgrade() -> None:
    op.execute(sa.text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
    op.execute(sa.text(_NORMALIZE_FUNCTION_SQL))
    op.execute(
        sa.text(
            "CREATE INDEX ix_titles__original_title_fts ON titles USING gin "
            "(to_tsvector('simple'::regconfig, mh_search_normalize(original_title)))"
        )
    )
    op.execute(
        sa.text(
            "CREATE INDEX ix_titles__original_title_trgm ON titles USING gin "
            "(mh_search_normalize(original_title) gin_trgm_ops)"
        )
    )
    op.execute(
        sa.text(
            "CREATE INDEX ix_title_translations__title_fts ON title_translations USING gin "
            "(to_tsvector('simple'::regconfig, mh_search_normalize(title)))"
        )
    )
    op.execute(
        sa.text(
            "CREATE INDEX ix_title_translations__overview_fts ON title_translations USING gin "
            "(to_tsvector('simple'::regconfig, mh_search_normalize(coalesce(overview, ''))))"
        )
    )
    op.execute(
        sa.text(
            "CREATE INDEX ix_title_translations__title_trgm ON title_translations USING gin "
            "(mh_search_normalize(title) gin_trgm_ops)"
        )
    )
    op.execute(
        sa.text(
            "CREATE INDEX ix_people__original_name_fts ON people USING gin "
            "(to_tsvector('simple'::regconfig, mh_search_normalize(original_name)))"
        )
    )
    op.execute(
        sa.text(
            "CREATE INDEX ix_people__original_name_trgm ON people USING gin "
            "(mh_search_normalize(original_name) gin_trgm_ops)"
        )
    )
    op.execute(
        sa.text(
            "CREATE INDEX ix_person_translations__name_fts ON person_translations USING gin "
            "(to_tsvector('simple'::regconfig, mh_search_normalize(name)))"
        )
    )
    op.execute(
        sa.text(
            "CREATE INDEX ix_person_translations__name_trgm ON person_translations USING gin "
            "(mh_search_normalize(name) gin_trgm_ops)"
        )
    )


def downgrade() -> None:
    for index_name in reversed(_SEARCH_INDEXES):
        op.execute(sa.text(f"DROP INDEX IF EXISTS {index_name}"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS mh_search_normalize(text)"))
