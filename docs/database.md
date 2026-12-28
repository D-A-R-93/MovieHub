# MovieHub Database Design

Status: **Phases 2, 3, 4, and 6 implemented** (2026-12-28). Alembic revision `0001_identity_audit` creates `users`, `user_profiles`, `user_preferences`, `user_identities`, `auth_sessions`, and `audit_logs`. Alembic revision `0002_catalog` creates the catalog tables (18 tables: titles/subtypes, translations, genres, people, credits, seasons, episodes, external IDs/ratings/videos, `catalog_sync_runs`) and the three catalog-linked favorite tables (`user_favorites`, `user_favorite_genres`, `user_favorite_people`). Alembic revision `0003_search_indexes` installs `pg_trgm`, adds the `mh_search_normalize(text)` SQL function, and builds 9 GIN full-text/trigram indexes; it creates no tables or data. Alembic revision `0004_streaming` creates `streaming_providers`, `streaming_sources`, and `subtitles` (constraints, partial indexes, and natural-key unique constraints; no seed rows). All four revisions have been applied to the development database and tested (downgrade to base + upgrade to head) on `moviehub_test`. The remaining tables below are still design-only and have no migrations yet; later phases implement the rest of this contract. No seed catalog data is shipped. Table names below are lower-case plural in PostgreSQL; upper-case names appear only in Mermaid ER diagrams.

## 1. Conventions

- **Engine:** PostgreSQL 17, UTF-8, timezone UTC at the database/container level. All timestamp columns are `timestamptz` (UTC semantics); never naive timestamps.
- **Primary keys:** `uuid` generated with `gen_random_uuid()` (UUIDv4; time-ordered UUIDv7 may be introduced later without schema change). Join tables use composite natural primary keys as noted.
- **Naming:** `snake_case`; singular entity names in code map to plural table names. Index and constraint names are explicit and deterministic (`ix_<table>__<cols>`, `uq_<table>__<cols>`, `ck_<table>__<rule>`, `fk_<table>__<ref>`). SQLAlchemy naming conventions in `backend/app/db/base.py` enforce this; Phase 2, Phase 3, Phase 4, and Phase 6 constraint/index names match revisions `0001_identity_audit`, `0002_catalog`, `0003_search_indexes`, and `0004_streaming` exactly. PostgreSQL truncates identifiers beyond 63 characters, so `streaming_sources`' composite unique constraint is named `uq_streaming_sources__natural_key`.
- **Timestamps:** `created_at timestamptz NOT NULL DEFAULT now()`, `updated_at timestamptz NOT NULL DEFAULT now()` where rows mutate; `updated_at` is maintained by the ORM (`onupdate=utcnow`) with the database default as fallback (no hidden triggers). Append-only tables carry only `created_at` (or domain timestamps).
- **Soft deletion:** `deleted_at timestamptz NULL` only where listed (users, user-generated content, lists/collections). Unique constraints that should ignore deleted rows are partial indexes: `UNIQUE (...) WHERE deleted_at IS NULL`. Catalog rows are normally deactivated/merged rather than hard-deleted.
- **Translations:** normalized per-entity translation tables keyed by `(entity_id, locale)`. `locale` is a BCP-47-style tag (`varchar(10)`, e.g. `fa`, `en`, `fa-IR`); active UI locales in Phase 1 are `fa` and `en`. Fallback order at read time: requested locale → original language when a translation exists → `en` → `fa` → any available translation → original source title. Do not duplicate translations in JSONB.
- **Enumerated values:** `varchar` with named `CHECK` constraints for stable small state sets (easier, transactional migrations than PostgreSQL `ENUM` types). Application code mirrors these values in Python enums and tests.
- **Case-insensitive identifiers:** unique expression indexes on `lower(column)` instead of `citext`, avoiding extension coupling.
- **Foreign keys:** catalog-linked user data always references `titles.id`. There is no `movie_id`/`tv_show_id` pair or polymorphic `entity_type/entity_id` for catalog relations. Nullable FKs with "exactly one target" checks are reserved for moderation reports.
- **Uniqueness with nullable columns:** PostgreSQL 17 supports `UNIQUE NULLS NOT DISTINCT`, used for deduplicating rows that may have no season/episode (e.g. streaming sources, subtitles, watch history). Equivalent expression indexes may be used where more readable.
- **Indexes:** every FK column gets a supporting index unless covered by the leading column of an existing composite index. Access-path indexes are listed with each table; additional indexes require query evidence and a migration.
- **No secrets in the database:** provider credentials, bot tokens, JWT secrets, and database passwords are never stored in these tables. Streaming provider rows hold only policy metadata and public identifiers; adapter credentials live in server-side configuration/secret storage.
- **No media storage:** the database stores metadata, authorized deep links, and references to licensed/provider assets. It is not a video CDN or DRM store.

## 2. Entity overview

### 2.1 Identity and user foundations

```mermaid
erDiagram
    USERS ||--|| USER_PROFILES : "has profile"
    USERS ||--|| USER_PREFERENCES : "has preferences"
    USERS ||--o{ USER_IDENTITIES : "links identities"
    USERS ||--o{ AUTH_SESSIONS : "owns sessions"
    USERS ||--o{ USER_FOLLOWS : "follows / is followed"
    USERS ||--o{ USER_FAVORITES : "favorites titles"
    TITLES ||--o{ USER_FAVORITES : "favorited by"
    USERS ||--o{ USER_FAVORITE_GENRES : "prefers genres"
    GENRES ||--o{ USER_FAVORITE_GENRES : "preferred by"
    USERS ||--o{ USER_FAVORITE_PEOPLE : "prefers people"
    PEOPLE ||--o{ USER_FAVORITE_PEOPLE : "preferred by"
    USERS ||--o{ USER_ACTIVITY : "generates activity"
```

### 2.2 Catalog

```mermaid
erDiagram
    TITLES ||--o| MOVIES : "movie subtype"
    TITLES ||--o| TV_SHOWS : "series subtype"
    TITLES ||--o{ TITLE_TRANSLATIONS : "localized text"
    TITLES ||--o{ TITLE_GENRES : "classified as"
    GENRES ||--o{ TITLE_GENRES : "classifies"
    GENRES ||--o{ GENRE_TRANSLATIONS : "localized names"
    TITLES ||--o{ CREDITS : "has credits"
    PEOPLE ||--o{ CREDITS : "credited in"
    PEOPLE ||--o{ PERSON_TRANSLATIONS : "localized text"
    TV_SHOWS ||--o{ SEASONS : "contains"
    SEASONS ||--o{ SEASON_TRANSLATIONS : "localized text"
    SEASONS ||--o{ EPISODES : "contains"
    EPISODES ||--o{ EPISODE_TRANSLATIONS : "localized text"
    TITLES ||--o{ TITLE_EXTERNAL_IDS : "provider identifiers"
    TITLES ||--o{ TITLE_EXTERNAL_RATINGS : "sourced ratings"
    TITLES ||--o{ TITLE_VIDEOS : "official video links"
```

### 2.3 Streaming and watch parties

```mermaid
erDiagram
    STREAMING_PROVIDERS ||--o{ STREAMING_SOURCES : "offers"
    TITLES ||--o{ STREAMING_SOURCES : "available via"
    SEASONS ||--o{ STREAMING_SOURCES : "optional season target"
    EPISODES ||--o{ STREAMING_SOURCES : "optional episode target"
    TITLES ||--o{ SUBTITLES : "has subtitles"
    EPISODES ||--o{ SUBTITLES : "optional episode target"
    USERS ||--o{ WATCH_PARTIES : "hosts"
    TITLES ||--o{ WATCH_PARTIES : "watched in room"
    EPISODES ||--o{ WATCH_PARTIES : "optional episode target"
    STREAMING_SOURCES ||--o{ WATCH_PARTIES : "permitted source"
    WATCH_PARTIES ||--o{ WATCH_PARTY_MEMBERS : "has members"
    USERS ||--o{ WATCH_PARTY_MEMBERS : "participates"
    WATCH_PARTIES ||--o{ WATCH_PARTY_MESSAGES : "persists messages"
    USERS ||--o{ WATCH_PARTY_MESSAGES : "authors"
```

### 2.4 Library, social, notifications, operations

```mermaid
erDiagram
    USERS ||--o{ WATCH_HISTORY : "watches"
    TITLES ||--o{ WATCH_HISTORY : "watched title"
    EPISODES ||--o{ WATCH_HISTORY : "optional episode"
    USERS ||--o{ WATCHLISTS : "owns"
    WATCHLISTS ||--o{ WATCHLIST_ITEMS : "contains"
    TITLES ||--o{ WATCHLIST_ITEMS : "listed"
    USERS ||--o{ COLLECTIONS : "curates"
    COLLECTIONS ||--o{ COLLECTION_ITEMS : "contains"
    TITLES ||--o{ COLLECTION_ITEMS : "collected"
    USERS ||--o{ RATINGS : "rates"
    TITLES ||--o{ RATINGS : "rated"
    USERS ||--o{ REVIEWS : "writes"
    TITLES ||--o{ REVIEWS : "reviewed"
    REVIEWS ||--o{ REVIEW_COMMENTS : "has comments"
    USERS ||--o{ REVIEW_COMMENTS : "writes"
    USERS ||--o{ REPORTS : "files"
    USERS ||--o{ MODERATION_ACTIONS : "moderates"
    REPORTS ||--o{ MODERATION_ACTIONS : "resolved by"
    USERS ||--o{ SUBSCRIPTIONS : "follows titles"
    TITLES ||--o{ SUBSCRIPTIONS : "followed"
    USERS ||--o{ NOTIFICATION_PREFERENCES : "configures"
    USERS ||--o{ NOTIFICATIONS : "receives"
    TITLES ||--o{ NOTIFICATIONS : "about"
    USERS ||--o{ AUDIT_LOGS : "acts"
    CATALOG_SYNC_RUNS }o--o| USERS : "triggered by"
```

## 3. Identity, profiles, and preferences

### `users`

| Column | Type | Constraints / notes |
| --- | --- | --- |
| `id` | uuid | PK, default `gen_random_uuid()` |
| `username` | varchar(32) | NOT NULL; `CHECK (username ~ '^[a-z0-9_]{3,32}$')`; unique index on `lower(username)` |
| `email` | varchar(320) | NULL; unique index on `lower(email) WHERE email IS NOT NULL` |
| `password_hash` | text | NULL for Telegram/OAuth-only accounts; Argon2id encoded hash when present |
| `role` | varchar(16) | NOT NULL DEFAULT `'user'`; CHECK IN (`user`, `moderator`, `admin`) |
| `status` | varchar(16) | NOT NULL DEFAULT `'active'`; CHECK IN (`active`, `suspended`, `deleted`) |
| `email_verified_at` | timestamptz | NULL |
| `last_login_at` | timestamptz | NULL |
| `created_at`, `updated_at` | timestamptz | NOT NULL DEFAULT `now()` |
| `deleted_at` | timestamptz | NULL; soft deletion |

Service invariant: a user must have at least one usable identity (password, OAuth, or Telegram) before activation; bot/Telegram-only users are created with `password_hash IS NULL`. Hard deletion is not the default; anonymization/deletion workflows update `status`, `deleted_at`, and identity rows.

### `user_profiles`

| Column | Type | Constraints / notes |
| --- | --- | --- |
| `user_id` | uuid | PK, FK → `users(id)` ON DELETE CASCADE |
| `display_name` | varchar(80) | NOT NULL |
| `bio` | varchar(500) | NULL |
| `avatar_url`, `banner_url` | text | NULL; uploaded/object-storage or approved remote URL |
| `locale` | varchar(10) | NOT NULL DEFAULT `'fa'`; CHECK IN (`fa`, `en`) for current UI locales |
| `profile_visibility` | varchar(16) | NOT NULL DEFAULT `'public'`; CHECK IN (`public`, `followers`, `private`) |
| `created_at`, `updated_at` | timestamptz | NOT NULL DEFAULT `now()` |

### `user_preferences`

| Column | Type | Constraints / notes |
| --- | --- | --- |
| `user_id` | uuid | PK, FK → `users(id)` ON DELETE CASCADE |
| `preferred_locale` | varchar(10) | NOT NULL DEFAULT `'fa'`; CHECK IN (`fa`, `en`) |
| `preferred_region` | char(2) | NULL; ISO 3166-1 alpha-2, validated uppercase |
| `spoiler_level` | varchar(16) | NOT NULL DEFAULT `'moderate'`; CHECK IN (`none`, `moderate`, `strict`) |
| `autoplay_trailers` | boolean | NOT NULL DEFAULT false |
| `reduced_motion` | boolean | NOT NULL DEFAULT false |
| `recommendation_enabled` | boolean | NOT NULL DEFAULT true |
| `updated_at` | timestamptz | NOT NULL DEFAULT `now()` |

### `user_identities`

| Column | Type | Constraints / notes |
| --- | --- | --- |
| `id` | uuid | PK |
| `user_id` | uuid | NOT NULL, FK → `users(id)` ON DELETE CASCADE; indexed |
| `provider` | varchar(32) | NOT NULL; CHECK IN (`telegram`, `google`, `email`) — extend via migration |
| `provider_subject` | varchar(191) | NOT NULL; provider's stable subject (Telegram user id as decimal string, OAuth `sub`, normalized email) |
| `provider_username` | varchar(128) | NULL; display hint refreshed after verification only |
| `created_at`, `last_used_at` | timestamptz | NOT NULL DEFAULT `now()` |

Constraints: `UNIQUE (provider, provider_subject)`, `UNIQUE (user_id, provider)`. Telegram fields are written only after server-side `initData` validation.

### `auth_sessions`

| Column | Type | Constraints / notes |
| --- | --- | --- |
| `id` | uuid | PK |
| `user_id` | uuid | NOT NULL, FK → `users(id)` ON DELETE CASCADE |
| `refresh_token_hash` | char(64) | NOT NULL UNIQUE; SHA-256 hex of opaque refresh token; raw token never stored |
| `user_agent` | varchar(512) | NULL; truncated |
| `ip_hash` | char(64) | NULL; privacy-preserving hash |
| `created_at`, `last_used_at` | timestamptz | NOT NULL DEFAULT `now()` |
| `expires_at` | timestamptz | NOT NULL |
| `revoked_at` | timestamptz | NULL |
| `revoked_reason` | varchar(32) | NULL; CHECK IN (`logout`, `rotated`, `reuse_detected`, `account_deleted`, `admin`) |

Indexes: partial `(user_id, expires_at) WHERE revoked_at IS NULL`; `(expires_at)` for cleanup. Rotation inserts a new session row (or rotates hash) and marks the old one revoked in one transaction; reuse of a revoked token revokes the family. Implemented checks: `refresh_token_hash` and `ip_hash` are 64 lowercase hex characters (SHA-256 / HMAC-SHA-256).

### User preference links and social graph

- **`user_follows`** — `follower_id uuid` FK → `users` CASCADE, `followee_id uuid` FK → `users` CASCADE, `created_at`. PK `(follower_id, followee_id)`, `CHECK (follower_id <> followee_id)`, index `(followee_id, created_at DESC)`.
- **`user_favorites`** — `user_id uuid` FK → `users` CASCADE, `title_id uuid` FK → `titles` CASCADE, `created_at`. PK `(user_id, title_id)`, index `(title_id, created_at DESC)` and `(user_id, created_at DESC)`. Title-level.
- **`user_favorite_genres`** — `user_id` FK → `users` CASCADE, `genre_id` FK → `genres` CASCADE, `created_at`. PK `(user_id, genre_id)`, index `(genre_id)`.
- **`user_favorite_people`** — `user_id` FK → `users` CASCADE, `person_id` FK → `people` CASCADE, `created_at`. PK `(user_id, person_id)`, index `(person_id)`.

### `user_activity`

Append-only user-facing activity feed (distinct from operational `audit_logs`).

| Column | Type | Constraints / notes |
| --- | --- | --- |
| `id` | uuid | PK |
| `user_id` | uuid | NOT NULL, FK → `users(id)` ON DELETE CASCADE |
| `activity_type` | varchar(32) | NOT NULL; CHECK IN (`rated`, `reviewed`, `watchlisted`, `favorited`, `followed`, `watched`, `comment_added`, `joined_watch_party`) |
| `title_id` | uuid | NULL, FK → `titles(id)` ON DELETE SET NULL |
| `episode_id` | uuid | NULL, FK → `episodes(id)` ON DELETE SET NULL |
| `target_user_id` | uuid | NULL, FK → `users(id)` ON DELETE SET NULL |
| `metadata` | jsonb | NOT NULL DEFAULT `'{}'`; non-sensitive display context only |
| `created_at` | timestamptz | NOT NULL DEFAULT `now()` |

Indexes: `(user_id, created_at DESC)`, `(title_id, created_at DESC) WHERE title_id IS NOT NULL`. Feed visibility respects source-entity privacy at read time; retention and partitioning can be added in Phase 13.

## 4. Catalog

All tables in this section plus `user_favorites`/`user_favorite_genres`/`user_favorite_people` are implemented in revision `0002_catalog` (Phase 3). Implementation notes: the subtype rows for `titles.kind` and the `title_external_ids.media_type = titles.kind` invariant are service-enforced and covered by sync/API tests (no database trigger was added in revision 0002); SQLAlchemy/ORM models and repositories live in `backend/app/modules/catalog/`. The schema follows the contract below, with explicit named constraints/indexes asserted by `tests/integration/test_migrations.py`.

Phase 4 adds revision `0003_search_indexes`, which creates no tables, columns, or data. It installs the `pg_trgm` extension (`CREATE EXTENSION IF NOT EXISTS pg_trgm`), creates `mh_search_normalize(text)`, and adds 9 GIN indexes over normalized titles, overviews, and person names.

### Search normalization function and indexes (revision `0003_search_indexes`)

`mh_search_normalize(text) RETURNS text` is declared `LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE` so it can be used directly in expression indexes. It applies `normalize(..., NFKD)`, removes combining marks and Arabic/Persian diacritics, harakat, tatweel, ZWNJ/ZWJ, and bidi controls (code points `U+0300–U+036F`, `U+064B–U+065F`, `U+0670`, `U+0640`, `U+200C–U+200F`), folds Arabic letter variants to Persian forms (`ي→ی`, `ك→ک`, `ة→ه`, `أ/إ/آ/ٱ→ا`, `ى/ئ→ی`, `ؤ→و`, and deletes `ء`), lowercases, collapses whitespace runs, and trims. `backend/app/modules/catalog/search.py` provides the Python mirror `normalize_search_text`; an integration test asserts SQL/Python parity across Persian/Arabic variants and diacritics.

The 9 GIN indexes are all expression indexes over `to_tsvector('simple', mh_search_normalize(...))` or `mh_search_normalize(...) gin_trgm_ops`:

- `ix_titles__original_title_fts` on `titles (to_tsvector('simple', mh_search_normalize(original_title)))`
- `ix_titles__original_title_trgm` on `titles (mh_search_normalize(original_title) gin_trgm_ops)`
- `ix_title_translations__title_fts` on `title_translations (to_tsvector('simple', mh_search_normalize(title)))`
- `ix_title_translations__overview_fts` on `title_translations (to_tsvector('simple', mh_search_normalize(coalesce(overview, ''))))`
- `ix_title_translations__title_trgm` on `title_translations (mh_search_normalize(title) gin_trgm_ops)`
- `ix_people__original_name_fts` on `people (to_tsvector('simple', mh_search_normalize(original_name)))`
- `ix_people__original_name_trgm` on `people (mh_search_normalize(original_name) gin_trgm_ops)`
- `ix_person_translations__name_fts` on `person_translations (to_tsvector('simple', mh_search_normalize(name)))`
- `ix_person_translations__name_trgm` on `person_translations (mh_search_normalize(name) gin_trgm_ops)`

Downgrade drops the 9 indexes and `mh_search_normalize(text)` and intentionally leaves the `pg_trgm` extension installed. Search queries are defined in `backend/app/modules/catalog/repository.py` (`search_titles`, `search_people`) and use the `simple` text-search configuration with `websearch_to_tsquery('simple', q_norm)`, trigram similarity, and the normalization function on both indexed and query sides; all query values are bound parameters. The revision is verified by `tests/integration/test_migrations.py` and the Phase 4 search integration tests.

### `titles` (shared supertype)

| Column | Type | Constraints / notes |
| --- | --- | --- |
| `id` | uuid | PK |
| `kind` | varchar(16) | NOT NULL; CHECK IN (`movie`, `tv_show`) |
| `slug` | varchar(160) | NOT NULL UNIQUE; canonical lowercase URL slug, stable once public |
| `original_title` | varchar(500) | NOT NULL; source-language title |
| `original_language` | varchar(10) | NOT NULL; BCP-47 / ISO 639-1 primary language |
| `status` | varchar(24) | NOT NULL DEFAULT `'announced'`; CHECK IN (`announced`, `in_production`, `post_production`, `released`, `returning_series`, `ended`, `canceled`) |
| `first_release_date` | date | NULL; movie release date or series first air date |
| `popularity` | numeric(10,3) | NOT NULL DEFAULT 0; CHECK `>= 0` |
| `vote_average` | numeric(3,1) | NOT NULL DEFAULT 0; CHECK `BETWEEN 0 AND 10` (aggregate provider score) |
| `vote_count` | integer | NOT NULL DEFAULT 0; CHECK `>= 0` |
| `poster_url`, `backdrop_url` | text | NULL; approved provider/asset URLs, not rehosted without rights |
| `merged_into_title_id` | uuid | NULL, FK → `titles(id)` ON DELETE SET NULL; CHECK `merged_into_title_id <> id`; duplicate/alias pointer |
| `last_synced_at` | timestamptz | NULL |
| `created_at`, `updated_at` | timestamptz | NOT NULL DEFAULT `now()` |
| `deleted_at` | timestamptz | NULL; archive only after merge/removal review |

Indexes: `(kind, popularity DESC) WHERE deleted_at IS NULL`; `(first_release_date DESC) WHERE deleted_at IS NULL`; `(original_language)`; `(merged_into_title_id)`; unique `slug`. A canonical title has `merged_into_title_id IS NULL`; catalog services redirect aliases.

### `movies` and `tv_shows` (1:1 subtypes)

- **`movies`** — `title_id uuid PK, FK → titles(id) ON DELETE CASCADE`; `runtime_minutes integer NULL CHECK (runtime_minutes > 0)`; `budget bigint NULL CHECK (budget >= 0)`; `revenue bigint NULL CHECK (revenue >= 0)`; `created_at`, `updated_at`.
- **`tv_shows`** — `title_id uuid PK, FK → titles(id) ON DELETE CASCADE`; `last_air_date date NULL`; `number_of_seasons integer NULL CHECK (number_of_seasons >= 0)`; `number_of_episodes integer NULL CHECK (number_of_episodes >= 0)`; `in_production boolean NOT NULL DEFAULT false`; `created_at`, `updated_at`.

**Subtype invariants:** a row in `titles` with `kind='movie'` has exactly one `movies` row and no `tv_shows` row; `kind='tv_show'` the reverse. Status compatibility (`returning_series`/`ended`/`canceled` only for series) is service-enforced and covered by migration integration tests. If bulk ingestion bypasses services, deferred constraint triggers can enforce both invariants in the same migration.

### Translations

All translation tables share PK `(entity_id, locale)`, `locale varchar(10) NOT NULL`, and an FK to the entity with ON DELETE CASCADE.

- **`title_translations`** — `(title_id, locale)` PK; `title varchar(500) NOT NULL` (localized display title); `overview text NULL`; `tagline varchar(500) NULL`. Index `(locale, title)`.
- **`genre_translations`** — `(genre_id, locale)` PK; `name varchar(120) NOT NULL`. Unique `(locale, lower(name))` as a quality guard, relaxed by migration if provider naming collides.
- **`person_translations`** — `(person_id, locale)` PK; `name varchar(300) NOT NULL`; `biography text NULL`.
- **`season_translations`** — `(season_id, locale)` PK; `name varchar(300) NOT NULL`; `overview text NULL`.
- **`episode_translations`** — `(episode_id, locale)` PK; `name varchar(300) NOT NULL`; `overview text NULL`.

### Genres, people, and credits

- **`genres`** — `id uuid PK`; `slug varchar(80) NOT NULL UNIQUE`; `created_at`, `updated_at`. Provider-independent canonical genre list; mapping from provider genre names to canonical genre rows belongs in sync code/config, not duplicate provider rows.
- **`title_genres`** — `title_id uuid FK → titles CASCADE`, `genre_id uuid FK → genres CASCADE`, `created_at`; PK `(title_id, genre_id)`, index `(genre_id)`. Covers both movies and TV (the original requirement's `movie_genres` role).
- **`people`** — `id uuid PK`; `slug varchar(160) NOT NULL UNIQUE`; `original_name varchar(300) NOT NULL`; `known_for_department varchar(32) NULL`; `birthday date NULL`; `deathday date NULL`; `place_of_birth varchar(255) NULL`; `profile_url text NULL`; `popularity numeric(10,3) NOT NULL DEFAULT 0 CHECK (popularity >= 0)`; `merged_into_person_id uuid NULL FK → people(id) ON DELETE SET NULL CHECK (merged_into_person_id <> id)`; `created_at`, `updated_at`. Check `deathday IS NULL OR birthday IS NULL OR deathday >= birthday`. Index on `merged_into_person_id`, `(original_name)`.
- **`credits`** — `id uuid PK`; `title_id uuid NOT NULL FK → titles ON DELETE CASCADE`; `person_id uuid NOT NULL FK → people ON DELETE RESTRICT` (merge/soft-delete people rather than cascading credits); `credit_type varchar(8) NOT NULL CHECK IN ('cast','crew')`; `character_name varchar(300) NULL`; `job varchar(100) NULL`; `department varchar(100) NULL`; `billing_order smallint NULL CHECK (billing_order >= 0)`; `created_at`, `updated_at`. Check: `(credit_type = 'cast' AND job IS NULL) OR (credit_type = 'crew' AND job IS NOT NULL)`. Expression unique index on `(title_id, person_id, credit_type, COALESCE(job, ''), COALESCE(character_name, ''))` prevents exact duplicates while allowing multiple roles. Indexes: `(title_id, credit_type, billing_order)`, `(person_id, credit_type)`. Credits are title-level; episode-level guest credits are a documented extension point.

### Seasons and episodes

- **`seasons`** — `id uuid PK`; `title_id uuid NOT NULL FK → tv_shows(title_id) ON DELETE CASCADE` (targets the subtype PK so only series can have seasons); `season_number integer NOT NULL CHECK (season_number >= 0)` (0 = specials); `air_date date NULL`; `episode_count integer NULL CHECK (episode_count >= 0)`; `poster_url text NULL`; `created_at`, `updated_at`. Unique `(title_id, season_number)`. Index `(title_id, season_number)`.
- **`episodes`** — `id uuid PK`; `season_id uuid NOT NULL FK → seasons ON DELETE CASCADE`; `episode_number integer NOT NULL CHECK (episode_number >= 1)`; `air_date date NULL`; `runtime_minutes integer NULL CHECK (runtime_minutes > 0)`; `still_url text NULL`; `created_at`, `updated_at`. Unique `(season_id, episode_number)`. Index `(season_id, air_date)`. The owning title is resolved through `seasons.title_id`; tables that reference episodes also carry `title_id` when required for access patterns.

### Provider identifiers, ratings, and videos

- **`title_external_ids`** — `id uuid PK`; `title_id uuid NOT NULL FK → titles ON DELETE CASCADE`; `provider varchar(32) NOT NULL` (e.g. `tmdb`, `imdb`, `tvdb`); `media_type varchar(16) NOT NULL CHECK IN ('movie','tv_show')`; `external_id varchar(191) NOT NULL`; `source_url text NULL`; `last_synced_at timestamptz NULL`; `created_at`. Constraints: `UNIQUE (provider, media_type, external_id)` (provider IDs from different media types never collide), `UNIQUE (title_id, provider, media_type)`, `CHECK` on `media_type`; consistency between `media_type` and `titles.kind` is service-enforced and tested by sync/API integration tests (no database trigger in `0002_catalog`). Index `(title_id)`. This table is the deduplication anchor for sync (`TMDB` is the only provider populated in Phase 3).
- **`title_external_ratings`** — `id uuid PK`; `title_id uuid NOT NULL FK → titles ON DELETE CASCADE`; `provider varchar(32) NOT NULL`; `score numeric(6,3) NOT NULL`; `max_score numeric(6,3) NOT NULL`; `vote_count integer NULL CHECK (vote_count >= 0)`; `source_url text NULL`; `fetched_at timestamptz NOT NULL DEFAULT now()`. Unique `(title_id, provider)`. Check `max_score > 0 AND score >= 0 AND score <= max_score`. Sourced external ratings stay separate from internal user `ratings`.
- **`title_videos`** — `id uuid PK`; `title_id uuid NOT NULL FK → titles ON DELETE CASCADE`; `provider varchar(32) NOT NULL` (e.g. `youtube`); `external_video_id varchar(128) NOT NULL`; `video_type varchar(16) NOT NULL CHECK IN ('trailer','teaser','clip','featurette','other')`; `name varchar(300) NULL`; `language varchar(10) NULL`; `is_official boolean NOT NULL DEFAULT false`; `published_at timestamptz NULL`; `thumbnail_url text NULL`; `created_at`. Unique `(provider, external_video_id)`; index `(title_id, video_type)`. Only official/authorized links; embedding follows the video platform's terms.

## 5. Streaming availability and subtitles

All three tables below are implemented in revision `0004_streaming` (Phase 6). SQLAlchemy models live in `backend/app/modules/streaming/models.py`; public reads and write invariants live in `StreamingService` (`streaming/service.py`), server-side policy in `streaming/policy.py`, and link validation in `streaming/links.py`. Constraint names/indexes are asserted by `tests/integration/test_migrations.py`, constraint behavior by `tests/integration/test_streaming_api.py`.

### `streaming_providers`

| Column | Type | Constraints / notes |
| --- | --- | --- |
| `id` | uuid | PK |
| `slug` | varchar(60) | NOT NULL UNIQUE; stable adapter/config key |
| `name` | varchar(120) | NOT NULL |
| `logo_url`, `homepage_url` | text | NULL |
| `integration_type` | varchar(16) | NOT NULL DEFAULT `'deep_link'`; CHECK IN (`deep_link`, `partner_api`, `manual`) |
| `watch_party_allowed` | boolean | NOT NULL DEFAULT false; explicit policy flag, default deny |
| `is_active` | boolean | NOT NULL DEFAULT true |
| `created_at`, `updated_at` | timestamptz | NOT NULL DEFAULT `now()` |

Rows carry policy and display metadata only. Provider credentials are never columns; adapters read them from server-side configuration. Enabling `watch_party_allowed` requires a configured provider agreement permitting shared viewing.

### `streaming_sources`

| Column | Type | Constraints / notes |
| --- | --- | --- |
| `id` | uuid | PK |
| `provider_id` | uuid | NOT NULL, FK → `streaming_providers(id)` ON DELETE RESTRICT |
| `title_id` | uuid | NOT NULL, FK → `titles(id)` ON DELETE CASCADE |
| `season_id` | uuid | NULL, FK → `seasons(id)` ON DELETE CASCADE |
| `episode_id` | uuid | NULL, FK → `episodes(id)` ON DELETE CASCADE |
| `region` | char(2) | NOT NULL; ISO 3166-1 alpha-2 uppercase |
| `offer_type` | varchar(16) | NOT NULL; CHECK IN (`flatrate`, `rent`, `buy`, `free`, `ads`) |
| `quality` | varchar(8) | NOT NULL DEFAULT `'unknown'`; CHECK IN (`sd`, `hd`, `uhd`, `unknown`) |
| `deep_link_url` | text | NOT NULL; provider-permitted URL only, validated against allowed hosts |
| `available_from`, `available_to` | date | NULL; CHECK `available_to IS NULL OR available_from IS NULL OR available_to >= available_from` |
| `last_verified_at` | timestamptz | NULL |
| `is_active` | boolean | NOT NULL DEFAULT true |
| `created_at`, `updated_at` | timestamptz | NOT NULL DEFAULT `now()` |

Constraints: `CHECK (episode_id IS NULL OR season_id IS NULL)` (`ck_streaming_sources__episode_requires_no_season`; target is title, one season, or one episode; an episode already implies its season), `ck_streaming_sources__region_format` (`region ~ '^[A-Z]{2}$'`), `ck_streaming_sources__availability_window`, and `UNIQUE NULLS NOT DISTINCT (provider_id, title_id, season_id, episode_id, region, offer_type, quality)` named `uq_streaming_sources__natural_key`. Indexes: `ix_streaming_sources__title_region_offer` on `(title_id, region, offer_type) WHERE is_active`, `ix_streaming_sources__provider_id`, `ix_streaming_sources__season_id` on `(season_id) WHERE season_id IS NOT NULL`, and `ix_streaming_sources__episode_id` on `(episode_id) WHERE episode_id IS NOT NULL`. Service invariants: season/episode belong to `title_id`; episode targets only TV; provider is active; deep links must pass the server-side allowlist; `partner_api` sources require a registered, configured adapter. Public availability reads additionally filter by active provider, availability window, and playback policy (default-deny).

### `subtitles`

| Column | Type | Constraints / notes |
| --- | --- | --- |
| `id` | uuid | PK |
| `title_id` | uuid | NOT NULL, FK → `titles(id)` ON DELETE CASCADE |
| `episode_id` | uuid | NULL, FK → `episodes(id)` ON DELETE CASCADE |
| `language` | varchar(10) | NOT NULL; BCP-47 tag |
| `label` | varchar(120) | NOT NULL; display name |
| `format` | varchar(8) | NOT NULL; CHECK IN (`vtt`, `srt`) |
| `source_url` | text | NOT NULL; licensed/provider-authorized or user-uploaded storage URL |
| `is_forced` | boolean | NOT NULL DEFAULT false |
| `is_sdh` | boolean | NOT NULL DEFAULT false |
| `source` | varchar(16) | NOT NULL; CHECK IN (`provider`, `licensed`, `user`) |
| `uploaded_by_user_id` | uuid | NULL, FK → `users(id)` ON DELETE SET NULL; required by service when `source='user'` |
| `created_at`, `updated_at` | timestamptz | NOT NULL DEFAULT `now()` |

Unique `NULLS NOT DISTINCT (title_id, episode_id, language, label, source_url)` (`uq_subtitles__title_episode_language_label_source_url`); index `ix_subtitles__title_episode_language` on `(title_id, episode_id, language)`. Service invariants: `episode_id` belongs to a TV title when present; `source='user'` requires `uploaded_by_user_id` and a clean HTTPS URL; `provider`/`licensed` URLs must be HTTPS on the configured subtitle host allowlist (default empty). Public subtitle reads expose metadata only for `provider`/`licensed` rows on allowlisted hosts and never return `source_url`; user uploads require rights attestation, moderation, and size/type validation when upload flows arrive (Phase 7+).

## 6. Library, ratings, reviews, and social

### `watch_history`

| Column | Type | Constraints / notes |
| --- | --- | --- |
| `id` | uuid | PK |
| `user_id` | uuid | NOT NULL, FK → `users(id)` ON DELETE CASCADE |
| `title_id` | uuid | NOT NULL, FK → `titles(id)` ON DELETE CASCADE |
| `episode_id` | uuid | NULL, FK → `episodes(id)` ON DELETE CASCADE |
| `progress_seconds` | integer | NOT NULL DEFAULT 0; CHECK `progress_seconds >= 0` |
| `duration_seconds` | integer | NULL; CHECK `duration_seconds > 0` |
| `completed` | boolean | NOT NULL DEFAULT false |
| `last_watched_at` | timestamptz | NOT NULL DEFAULT `now()` |
| `created_at`, `updated_at` | timestamptz | NOT NULL DEFAULT `now()` |

Unique `NULLS NOT DISTINCT (user_id, title_id, episode_id)` — one progress row per user/title (or per episode for TV). Indexes: `(user_id, last_watched_at DESC)` for Continue Watching; `(title_id)`; `(episode_id) WHERE episode_id IS NOT NULL`. Service clamps progress, computes completion against duration with a documented threshold, and forbids episode rows for movies. History is private by default.

### Watchlists and collections (title-level)

- **`watchlists`** — `id uuid PK`; `user_id uuid NOT NULL FK → users ON DELETE CASCADE`; `name varchar(120) NOT NULL`; `description varchar(500) NULL`; `is_default boolean NOT NULL DEFAULT false`; `is_public boolean NOT NULL DEFAULT false`; `share_slug varchar(32) NULL UNIQUE` (unguessable token for shared read access); `created_at`, `updated_at`, `deleted_at timestamptz NULL`. Partial unique indexes: `(user_id, lower(name)) WHERE deleted_at IS NULL`; `(user_id) WHERE is_default AND deleted_at IS NULL` (at most one default watchlist). Index `(user_id, updated_at DESC) WHERE deleted_at IS NULL`.
- **`watchlist_items`** — `watchlist_id uuid FK → watchlists ON DELETE CASCADE`, `title_id uuid FK → titles ON DELETE CASCADE`, `added_at timestamptz NOT NULL DEFAULT now()`. PK `(watchlist_id, title_id)`; index `(title_id)`, `(watchlist_id, added_at DESC)`. Deleting a list cascades items; removing a title deletes the item.
- **`collections`** — `id uuid PK`; `owner_id uuid NOT NULL FK → users ON DELETE CASCADE`; `title varchar(140) NOT NULL`; `description text NULL`; `visibility varchar(16) NOT NULL DEFAULT 'private' CHECK IN ('private','unlisted','public')`; `share_slug varchar(32) NULL UNIQUE`; `cover_title_id uuid NULL FK → titles ON DELETE SET NULL`; `created_at`, `updated_at`, `deleted_at`. Partial unique `(owner_id, lower(title)) WHERE deleted_at IS NULL`; index `(owner_id, updated_at DESC) WHERE deleted_at IS NULL`, `(visibility) WHERE visibility = 'public'`.
- **`collection_items`** — `collection_id uuid FK → collections ON DELETE CASCADE`, `title_id uuid FK → titles ON DELETE CASCADE`, `position integer NOT NULL DEFAULT 0 CHECK (position >= 0)`, `note varchar(500) NULL`, `added_at timestamptz NOT NULL DEFAULT now()`. PK `(collection_id, title_id)`; index `(collection_id, position, added_at)`, `(title_id)`. Ordering is service-managed to avoid constraint churn when reordering.

### Ratings and reviews (title-level)

- **`ratings`** — `user_id uuid FK → users ON DELETE CASCADE`, `title_id uuid FK → titles ON DELETE CASCADE`, `score smallint NOT NULL CHECK (score BETWEEN 1 AND 10)`, `created_at`, `updated_at`. PK `(user_id, title_id)`; index `(title_id, score)`; optional aggregate cache on titles later. One rating per user/title. Episode ratings are a documented extension point (new table + API), not silently implied.
- **`reviews`** — `id uuid PK`; `user_id uuid NOT NULL FK → users ON DELETE CASCADE`; `title_id uuid NOT NULL FK → titles ON DELETE CASCADE`; `body text NOT NULL CHECK (char_length(body) BETWEEN 1 AND 10000)` (service enforces minimum quality length); `contains_spoilers boolean NOT NULL DEFAULT false`; `language varchar(10) NOT NULL DEFAULT 'fa'`; `status varchar(16) NOT NULL DEFAULT 'published' CHECK IN ('pending','published','hidden','removed')`; `created_at`, `updated_at`, `deleted_at`. Partial unique `(user_id, title_id) WHERE deleted_at IS NULL` (one active review per user per title); index `(title_id, created_at DESC) WHERE status = 'published' AND deleted_at IS NULL`; `(user_id, created_at DESC)`.
- **`review_comments`** — `id uuid PK`; `review_id uuid NOT NULL FK → reviews ON DELETE CASCADE`; `user_id uuid NOT NULL FK → users ON DELETE CASCADE`; `parent_comment_id uuid NULL FK → review_comments(id) ON DELETE CASCADE`; `body text NOT NULL CHECK (char_length(body) BETWEEN 1 AND 2000)`; `status varchar(16) NOT NULL DEFAULT 'published' CHECK IN ('pending','published','hidden','removed')`; `created_at`, `updated_at`, `deleted_at`. Indexes `(review_id, created_at)`, `(user_id)`, `(parent_comment_id) WHERE parent_comment_id IS NOT NULL`. Service limits thread depth, prevents cycles, and validates that parent belongs to the same review.

### Moderation

- **`reports`** — `id uuid PK`; `reporter_id uuid NULL FK → users ON DELETE SET NULL` (report survives reporter account deletion); target columns `review_id uuid NULL FK → reviews ON DELETE CASCADE`, `review_comment_id uuid NULL FK → review_comments ON DELETE CASCADE`, `reported_user_id uuid NULL FK → users ON DELETE CASCADE`; `CHECK (num_nonnulls(review_id, review_comment_id, reported_user_id) = 1)`; `reason varchar(32) NOT NULL CHECK IN ('spam','abuse','harassment','spoilers','illegal','other')`; `details varchar(2000) NULL`; `status varchar(16) NOT NULL DEFAULT 'open' CHECK IN ('open','reviewing','resolved','dismissed')`; `resolved_by uuid NULL FK → users ON DELETE SET NULL`; `resolved_at timestamptz NULL`; `created_at`, `updated_at`. Indexes: `(status, created_at)`, each target column, `(reporter_id)`. Service prevents duplicate open reports by the same reporter for the same target (partial unique expression index if needed in migration).
- **`moderation_actions`** — append-only audit of moderation decisions. `id uuid PK`; `report_id uuid NULL FK → reports ON DELETE SET NULL`; `moderator_id uuid NULL FK → users ON DELETE SET NULL`; `target_type varchar(16) NOT NULL CHECK IN ('review','comment','user','title')`; `target_id uuid NOT NULL`; `action varchar(24) NOT NULL CHECK IN ('hide','remove','restore','warn','suspend','reinstate','dismiss')`; `reason varchar(500) NULL`; `notes text NULL`; `metadata jsonb NOT NULL DEFAULT '{}'`; `created_at timestamptz NOT NULL DEFAULT now()`. Indexes `(target_type, target_id, created_at DESC)`, `(moderator_id, created_at DESC)`, `(report_id)`. `target_id` is an intentionally audited reference without FK so history survives target deletion.

## 7. Subscriptions, notifications, and watch parties

### `subscriptions`

Title follow for update notifications; **not** billing or payment. No payment data exists in this schema.

`user_id uuid FK → users ON DELETE CASCADE`, `title_id uuid FK → titles ON DELETE CASCADE`, `notify_new_seasons boolean NOT NULL DEFAULT true`, `notify_new_episodes boolean NOT NULL DEFAULT true`, `notify_streaming_changes boolean NOT NULL DEFAULT true`, `created_at`, `updated_at`. PK `(user_id, title_id)`; index `(title_id)` for fan-out lookup, `(user_id, updated_at DESC)`.

### `notification_preferences`

`user_id uuid FK → users ON DELETE CASCADE`, `channel varchar(16) NOT NULL CHECK IN ('in_app','email','telegram','push')`, `event_type varchar(32) NOT NULL CHECK IN ('release_reminder','new_episode','streaming_available','watch_party_invite','watch_party_started','social_follow','review_reply','moderation')`, `enabled boolean NOT NULL DEFAULT true`, `updated_at`. PK `(user_id, channel, event_type)`. Missing rows use product defaults defined by the notifications service (not each caller).

### `notifications`

| Column | Type | Constraints / notes |
| --- | --- | --- |
| `id` | uuid | PK |
| `user_id` | uuid | NOT NULL, FK → `users(id)` ON DELETE CASCADE |
| `event_type` | varchar(32) | NOT NULL; CHECK same set as preferences |
| `title_id` | uuid | NULL, FK → `titles(id)` ON DELETE SET NULL |
| `episode_id` | uuid | NULL, FK → `episodes(id)` ON DELETE SET NULL |
| `actor_user_id` | uuid | NULL, FK → `users(id)` ON DELETE SET NULL |
| `watch_party_id` | uuid | NULL, FK → `watch_parties(id)` ON DELETE SET NULL (added after watch party table exists in migration ordering) |
| `payload` | jsonb | NOT NULL DEFAULT `'{}'`; small presentation data, never secrets or private message bodies |
| `deduplication_key` | varchar(200) | NOT NULL; idempotency key per user/event/source |
| `read_at` | timestamptz | NULL |
| `created_at` | timestamptz | NOT NULL DEFAULT `now()` |
| `expires_at` | timestamptz | NULL; retention/cleanup |

Constraint: `UNIQUE (user_id, deduplication_key)`. Indexes: `(user_id, created_at DESC)`, partial `(user_id, created_at DESC) WHERE read_at IS NULL` for unread counts. Fan-out jobs use `INSERT ... ON CONFLICT DO NOTHING` on the dedup key; delivery channels have their own retry/idempotency handling in the notifications service. Episode-aware.

### `watch_parties`

| Column | Type | Constraints / notes |
| --- | --- | --- |
| `id` | uuid | PK |
| `host_user_id` | uuid | NOT NULL, FK → `users(id)` ON DELETE RESTRICT (account deletion transfers/ends rooms first) |
| `title_id` | uuid | NOT NULL, FK → `titles(id)` ON DELETE CASCADE |
| `episode_id` | uuid | NULL, FK → `episodes(id)` ON DELETE CASCADE |
| `streaming_source_id` | uuid | NULL, FK → `streaming_sources(id)` ON DELETE SET NULL; source permitting watch-party playback |
| `room_code` | varchar(24) | NOT NULL UNIQUE; unguessable invite code (random, not sequential) |
| `status` | varchar(16) | NOT NULL DEFAULT `'lobby'`; CHECK IN (`lobby`,`active`,`ended`,`canceled`) (scheduled rooms open in `lobby` at `scheduled_for`) |
| `visibility` | varchar(16) | NOT NULL DEFAULT `'private'`; CHECK IN (`private`,`unlisted`) — invite/link only in this phase |
| `is_locked` | boolean | NOT NULL DEFAULT false; host can block new joins |
| `scheduled_for` | timestamptz | NULL |
| `started_at`, `ended_at` | timestamptz | NULL; CHECK `ended_at IS NULL OR started_at IS NULL OR ended_at >= started_at` |
| `expires_at` | timestamptz | NOT NULL; auto-expiry target |
| `created_at`, `updated_at` | timestamptz | NOT NULL DEFAULT `now()` |

Indexes: `(host_user_id)`, `(title_id, status)`, `(status, expires_at)`. **Policy invariant:** a room may use a title/episode only when an active `streaming_source` (or provider policy record) explicitly permits watch-party playback; `streaming_providers.watch_party_allowed` must be true and the integration must be authorized. Creation/source changes are rejected otherwise; enforced in service transactions and migration-level integration tests/trigger. MovieHub never transmits or re-hosts video: it synchronizes controls while playback happens in the provider's player. Live playback state (position, play/pause, revision, presence) is ephemeral Redis state, not stored here.

### `watch_party_members`

`party_id uuid FK → watch_parties ON DELETE CASCADE`, `user_id uuid FK → users ON DELETE CASCADE`, `role varchar(16) NOT NULL DEFAULT 'guest' CHECK IN ('host','moderator','guest')`, `status varchar(16) NOT NULL DEFAULT 'invited' CHECK IN ('invited','joined','left','removed')`, `invited_by_user_id uuid NULL FK → users ON DELETE SET NULL`, `invited_at timestamptz NOT NULL DEFAULT now()`, `joined_at timestamptz NULL`, `left_at timestamptz NULL`. PK `(party_id, user_id)`. Partial unique `(party_id) WHERE role = 'host' AND status IN ('invited','joined')` ensures one host; host transfer updates roles in one transaction. Index `(user_id, status)`.

### `watch_party_messages`

`id uuid PK`; `party_id uuid NOT NULL FK → watch_parties ON DELETE CASCADE`; `user_id uuid NULL FK → users ON DELETE SET NULL` (NULL = system message); `message_type varchar(16) NOT NULL CHECK IN ('chat','reaction','system')`; `body varchar(2000) NULL`; `reaction varchar(32) NULL`; `created_at timestamptz NOT NULL DEFAULT now()`; `deleted_at timestamptz NULL`. Checks: `chat` requires non-null `body` and null `reaction`; `reaction` requires non-null `reaction` and null `body`; `system` requires non-null `body`. Index `(party_id, created_at DESC) WHERE deleted_at IS NULL`. Ephemeral playback events are not persisted here; only chat/reactions/system notices that need history are.

## 8. Operations

- **`audit_logs`** — append-only administrative/security audit (implemented in revision `0001_identity_audit`). `id uuid PK`; `actor_user_id uuid NULL FK → users ON DELETE SET NULL` (NULL for system jobs); `action varchar(80) NOT NULL`; `entity_type varchar(60) NULL`; `entity_id uuid NULL`; `request_id varchar(64) NULL`; `ip_hash char(64) NULL CHECK (ip_hash ~ '^[0-9a-f]{64}$')` (HMAC-SHA-256 of client IP, never raw); `metadata jsonb NOT NULL DEFAULT '{}'` (diff/context without secrets or raw bodies); `created_at timestamptz NOT NULL DEFAULT now()`. Indexes `(actor_user_id, created_at)`, `(entity_type, entity_id, created_at)`, `(created_at)`. No update/delete API; retention policy established in Phase 13.
- **`catalog_sync_runs`** (implemented in `0002_catalog`) — `id uuid PK`; `provider varchar(32) NOT NULL`; `job_type varchar(16) NOT NULL CHECK IN ('full','incremental','refresh')`; `status varchar(16) NOT NULL DEFAULT 'running' CHECK IN ('running','succeeded','partial','failed')`; `cursor text NULL`; `items_processed integer NOT NULL DEFAULT 0 CHECK (items_processed >= 0)`; `items_created integer NOT NULL DEFAULT 0 CHECK (items_created >= 0)`; `items_updated integer NOT NULL DEFAULT 0 CHECK (items_updated >= 0)`; `items_skipped integer NOT NULL DEFAULT 0 CHECK (items_skipped >= 0)`; `items_failed integer NOT NULL DEFAULT 0 CHECK (items_failed >= 0)`; `error_summary varchar(2000) NULL` (sanitized; never credentials/provider payload dumps); `triggered_by_user_id uuid NULL FK → users(id) ON DELETE SET NULL`; `started_at timestamptz NOT NULL DEFAULT now()`; `finished_at timestamptz NULL` with `CHECK (finished_at IS NULL OR finished_at >= started_at)`. Partial unique `uq_catalog_sync_runs__provider_job_type_running` on `(provider, job_type) WHERE status = 'running'` prevents duplicate concurrent syncs (PostgreSQL normalizes the predicate to `status::text = 'running'::text`); indexes `(provider, started_at DESC)`, `(status) WHERE status = 'running'`, and `(triggered_by_user_id)`. Phase 3 writes runs only from the sync service (CLI/Celery task); there is no admin API yet.

## 9. Deferred tables (explicitly not in Phases 1–4)

Phase 8 introduces discovery/personalization tables in their own migration: `keywords` (+ translations), `title_keywords`, `moods`, `mood_translations`, `title_moods`, `user_recommendations` (per-user ranked cache with score, reason, algorithm version, expiry), and `similar_titles` (title-to-title cache). Recommendation caches are derived data; deleting them must never lose user data. `pgvector` or other extensions are added only if a measured retrieval need justifies them.

Additional extension points, explicitly deferred:

- Episode-level ratings and reviews (new tables referencing `episodes`, new APIs) — base schema is title-level.
- Episode-level credits — base credits are title-level.
- Billing/subscriptions payments — out of scope; `subscriptions` is a notification follow only.
- Public/global watch-party rooms and user-generated streaming providers — not in base design.
- Content delivery/CDN/DRM key storage — never in MovieHub's database; playback remains with authorized providers.

## 10. Requirement-to-table mapping

| Product requirement | Table(s) in this design |
| --- | --- |
| users, user_profiles, user_preferences | `users`, `user_profiles`, `user_preferences` |
| movies, tv_shows, seasons, episodes | `titles` + `movies` / `tv_shows` subtypes, `seasons`, `episodes` (+ translations) |
| genres, movie_genres | `genres`, `genre_translations`, `title_genres` (covers movies and TV) |
| people, credits | `people`, `person_translations`, `credits` |
| watch_history | `watch_history` (episode-aware) |
| watchlists, watchlist_items | `watchlists`, `watchlist_items` |
| collections, collection_items | `collections`, `collection_items` |
| ratings, reviews | `ratings`, `reviews`, `review_comments` |
| streaming_providers, streaming_sources | `streaming_providers`, `streaming_sources` |
| subtitles | `subtitles` |
| watch_parties, watch_party_members | `watch_parties`, `watch_party_members`, `watch_party_messages` |
| notifications | `notifications`, `notification_preferences` |
| subscriptions | `subscriptions` (title follow for updates; not billing) |
| user_activity | `user_activity` |
| external provider IDs / ratings / videos | `title_external_ids`, `title_external_ratings`, `title_videos` |
| moderation and operations | `reports`, `moderation_actions`, `audit_logs`, `catalog_sync_runs` |

## 11. Migration sequence

Applied migrations:

1. **Phase 2 — `0001_identity_audit` (implemented 2026-12-28):** `users`, `user_profiles`, `user_preferences`, `user_identities`, `auth_sessions`, `audit_logs` with full downgrade. SQLAlchemy base naming conventions/mixins live in `backend/app/db/base.py`. Verified by `tests/integration/test_migrations.py` (downgrade to base + upgrade to head on `moviehub_test`) and applied to the development database via `make migrate`.
2. **Phase 3 — `0002_catalog` (implemented 2026-12-28):** 18 catalog tables — `titles`, `movies`, `tv_shows`, `title_translations`, `genres`, `genre_translations`, `title_genres`, `people`, `person_translations`, `credits`, `seasons`, `season_translations`, `episodes`, `episode_translations`, `title_external_ids`, `title_external_ratings`, `title_videos`, `catalog_sync_runs` — plus `user_favorites`, `user_favorite_genres`, `user_favorite_people`, with full downgrade. Includes named PK/FK/unique/check constraints, partial indexes (`titles` list indexes, sync-run running indexes), expression unique indexes (`uq_genre_translations__locale_name_lower`, credit dedupe), and the partial unique index `uq_catalog_sync_runs__provider_job_type_running`. SQLAlchemy models live in `backend/app/modules/catalog/models.py`; sync/read services populate and query these tables. Verified by `tests/integration/test_migrations.py` (downgrade to base + upgrade to head on `moviehub_test`), sync/API integration tests, and applied to the development database via `make migrate` (`Running upgrade 0001_identity_audit -> 0002_catalog`).
3. **Phase 4 — `0003_search_indexes` (implemented 2026-12-28):** `CREATE EXTENSION IF NOT EXISTS pg_trgm`; SQL function `mh_search_normalize(text)` (`IMMUTABLE STRICT PARALLEL SAFE`; NFKD, mark/harakat/tatweel/ZWNJ/ZWJ/bidi removal, Arabic→Persian folding, lowercase, whitespace collapse/trim); 9 GIN indexes (`ix_titles__original_title_fts`, `ix_titles__original_title_trgm`, `ix_title_translations__title_fts`, `ix_title_translations__overview_fts`, `ix_title_translations__title_trgm`, `ix_people__original_name_fts`, `ix_people__original_name_trgm`, `ix_person_translations__name_fts`, `ix_person_translations__name_trgm`). No tables, columns, or data changes. Downgrade drops the 9 indexes and the function and leaves the `pg_trgm` extension installed. Verified by `tests/integration/test_migrations.py` (downgrade to base + upgrade to head) and Phase 4 search integration tests, and applied to the development database via `make migrate` (`Running upgrade 0002_catalog -> 0003_search_indexes`).

4. **Phase 6 — `0004_streaming` (implemented 2026-12-28):** `streaming_providers` (`integration_type` CHECK `deep_link|partner_api|manual`, `watch_party_allowed` default false, `is_active`, unique `slug`), `streaming_sources` (provider/title/season/episode FKs with `RESTRICT` on provider and `CASCADE` on catalog rows; region/offer/quality/window/episode-vs-season CHECKs; `uq_streaming_sources__natural_key` NULLS NOT DISTINCT; four indexes including partial active/season/episode indexes), and `subtitles` (title/episode/user FKs, format/source CHECKs, `uq_subtitles__title_episode_language_label_source_url` NULLS NOT DISTINCT, `(title_id, episode_id, language)` index), with full downgrade. SQLAlchemy models live in `backend/app/modules/streaming/models.py`. Verified by `tests/integration/test_migrations.py` (downgrade to base + upgrade to head) and streaming integration tests, and applied to the development database (`Running upgrade 0003_search_indexes -> 0004_streaming`; `alembic current` → `0004_streaming (head)`).

Phase 5 (frontend only, implemented 2026-12-28) added **no revision, tables, columns, indexes, or data changes**.

Planned migrations (not yet created):

1. **Phase 7:** `watch_history`, `watchlists`, `watchlist_items`, `collections`, `collection_items` (favorite tables/APIs are partly present from `0002_catalog`; adjust only if measured needs require schema changes).
2. **Phase 8:** keywords/moods and recommendation caches (separate migration).
3. **Phase 9:** `watch_parties`, `watch_party_members`, `watch_party_messages`.
4. **Phase 10:** `ratings`, `reviews`, `review_comments`, `reports`, `moderation_actions`, `user_follows`, `user_activity`, `subscriptions`, `notification_preferences`, `notifications` (its `watch_party_id` FK references the Phase 9 table).
5. **Phase 12:** identity/provider field extensions only if required; no new credential storage.
6. **Phase 13:** operational indexes, partitioning/retention, and any performance-driven additions with measured query evidence.

Migration rules: every schema change ships as an Alembic revision with a tested upgrade path on an empty database and on a database at the previous revision; destructive operations use expand/migrate/contract across releases; integration tests assert the critical constraints listed above (uniqueness, FKs, checks, subtype invariants, policy invariants); test fixtures are synthetic and never contain real provider credentials or unlicensed content.
