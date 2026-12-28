# MovieHub

MovieHub is a Persian-first (RTL), bilingual (English LTR) movie and TV discovery and social platform. This repository currently contains **Phases 0–6**: the architecture, database design, a running infrastructure foundation, the authentication/user-management foundation, the TMDB-backed catalog foundation (schema, sync service, provider adapter, and public read API), the search/filter discovery backend (PostgreSQL full-text/trigram indexes, search/people endpoints, and browse filters), the bilingual responsive frontend (design system, home rails, URL-synced search/discovery, title and person detail pages, and diagnostics), and the streaming availability layer (provider/source/subtitle schema, default-deny playback policy with server-side partner adapter protocol, TMDB watch-provider ingestion, where-to-watch and subtitle-metadata APIs, and the title-detail availability UI). Embedded player, watchlists/history, personalization, Watch Party, social features, admin UI, and Telegram integration are not implemented yet — they arrive phase by phase (see [docs/roadmap.md](docs/roadmap.md)).

> **Content rights and TMDB attribution:** MovieHub never assumes that metadata providers grant streaming or redistribution rights. It does not scrape unauthorized streaming sites, proxy protected video, circumvent DRM, or redistribute copyrighted media. Catalog and availability phases store only metadata, artwork URLs, official video references (trailers/clips), and provider-permitted deep links obtained through configured providers; metadata and availability rows are not permission to stream or host full titles. Playback is deep-link only unless a specific configured partner adapter explicitly permits embedding or sessions. This product uses the TMDB API but is not endorsed or certified by TMDB. No provider credentials belong in this repository, frontend code, or logs.

## What runs today (Phases 0–6)

- **One browser origin:** Nginx on `http://localhost:8080` routes `/api/*` and `/health/*` to FastAPI and everything else to Next.js.
- **Backend:** FastAPI (Python 3.13) with typed settings, structured JSON logs, request IDs, allowed-host checks, explicit CORS, uniform error envelopes, `/health/live` and `/health/ready`.
- **Identity and users (Phase 2):** Alembic revision `0001_identity_audit` creates `users`, `user_profiles`, `user_preferences`, `user_identities`, `auth_sessions`, and `audit_logs`. Layered `auth`, `users`, and `audit` modules under `backend/app/modules/` provide registration, login, refresh rotation with reuse detection, logout, CSRF-protected cookie auth (Bearer supported for non-browser clients), profile/preferences updates, account deletion/anonymization, Redis-backed hashed rate limiting, and audit logging.
- **Catalog and TMDB integration (Phase 3):** Alembic revision `0002_catalog` creates the catalog tables (`titles`, `movies`, `tv_shows`, translations, genres, people, credits, seasons, episodes, external IDs, external ratings, videos, `catalog_sync_runs`) plus `user_favorites`, `user_favorite_genres`, and `user_favorite_people`. A server-side TMDB adapter (`app/integrations/tmdb/`) sits behind a normalized provider interface, and `app/modules/catalog/` provides idempotent sync (full/incremental/refresh) plus public read endpoints for titles, movies, TV shows, seasons, episodes, genres, people, credits, external ratings, and videos.
- **Search and discovery backend (Phase 4):** Alembic revision `0003_search_indexes` enables `pg_trgm`, creates the immutable SQL normalizer `mh_search_normalize(text)` (NFKD decomposition plus diacritic/harakat/tatweel/ZWNJ/bidi-control removal, Arabic-to-Persian letter folding, lowercasing, whitespace collapse), and adds 9 GIN full-text/trigram indexes on original and localized title/person names and title overviews. Public endpoints `GET /api/v1/search` and `GET /api/v1/search/people` rank results by relevance (with locale weights and exact-title boosts) or browse sort allowlists; `GET /api/v1/titles`, `/movies`, and `/tv-shows` add filters for genre, year range, minimum rating, original language, and kind. Query construction is fully parameterized, cursors are bound to the request context by a fingerprint, and Persian/Arabic normalization is mirrored in Python with a database parity test.
- **Frontend product UI (Phase 5):** Next.js 16 App Router, React 19, TypeScript strict, Tailwind CSS v4, and shadcn-style primitives with a dark cinematic design system. Localized routes `/[locale]` cover the home page (`/fa`, `/en`), URL-synced search/discovery (`/search`), title detail (`/titles/[identifier]`, including TV seasons with lazy episode loading), person detail (`/people/[identifier]`), and diagnostics (`/status`). All data comes from the same-origin `/api/v1` catalog/search/people/streaming APIs through a typed, Zod-validated fetch client and TanStack Query hooks. Empty, loading, error, and not-found states are explicit; when the catalog has no rows the UI says so and shows no fake data. Title pages show where-to-watch offers when the streaming API returns permitted playable offers, and otherwise keep the honest playback-unavailable panel (Phase 6). Only official YouTube video references are rendered, as external links with `noopener noreferrer`. Images and external links are allowlisted (TMDB image host only; http/https or HTTPS-only for availability deep links). Persian RTL (default) and English LTR use CSS logical properties, skip link, landmarks, labeled controls, single `h1` per page, and the exact TMDB attribution in the footer on every page.
- **Streaming availability and subtitles (Phase 6):** Alembic revision `0004_streaming` creates `streaming_providers`, `streaming_sources`, and `subtitles`. `app/integrations/streaming/` defines a server-side partner adapter protocol/registry (no partner adapters ship); `app/modules/streaming/` provides default-deny playback policy (deep-link/manual/partner API, watch-party allowlist, embed/session gates), allowlisted strict-HTTPS link validation, TMDB watch-provider availability ingestion (`sync-availability` CLI and `streaming.sync_availability` task), public availability and subtitle-metadata endpoints, and service write invariants. The title-detail sidebar renders permitted where-to-watch offers with safe external links.
- **Worker:** Celery worker and beat against Redis (logical DBs 1 and 2) with `system.ping`, `catalog.sync_tmdb`, and `streaming.sync_availability` tasks; beat has no scheduled jobs yet.
- **Data:** PostgreSQL 17 (with an isolated `moviehub_test` database for integration tests) and Redis 7.4 with AOF on named volumes. Only Nginx is published to the host.
- **Frontend shell:** persistent header (primary navigation, quick search, locale switch preserving path and query) and footer with the TMDB attribution; `/fa` is the default locale (RTL), `/en` is English (LTR), and `/status` hosts the folded-in readiness diagnostics.
- **Quality:** Ruff, mypy, ESLint, TypeScript, pytest unit + integration tests, Vitest component/unit tests, and Playwright E2E tests through Nginx.

More detail: [docs/architecture.md](docs/architecture.md) · [docs/database.md](docs/database.md) · [docs/roadmap.md](docs/roadmap.md).

## Quick start

Prerequisites: Docker Engine/Desktop with Compose v2+ (tested with Docker 29.6 and Compose v5.3), GNU Make, `openssl`, `curl`, and `jq` (for `make verify`). Host Python/Node are not needed for the containerized workflow.

```bash
make dev      # creates .env if absent, builds, starts, waits for health, prints URLs
make migrate  # applies Alembic revisions 0001_identity_audit through 0004_streaming
make verify   # checks every service and the public HTTP endpoints
```

`make dev` does not run migrations; run `make migrate` after pulling or adding a revision. Without a TMDB key the catalog read API returns empty pages and sync reports `not_configured` (see below).

Then open:

| URL | Purpose |
| --- | --- |
| http://localhost:8080/fa | Persian home page (default, RTL) |
| http://localhost:8080/en | English home page (LTR) |
| http://localhost:8080/fa/search | Persian search/discovery (also `/en/search`, `/fa/people/<slug>`, `/fa/titles/<slug>`) |
| http://localhost:8080/fa/status | Persian service-readiness diagnostics (also `/en/status`) |
| http://localhost:8080/api/docs | FastAPI Swagger UI (development only) |
| http://localhost:8080/api/openapi.json | OpenAPI schema (development only) |
| http://localhost:8080/health/live | Liveness (no dependency checks) |
| http://localhost:8080/health/ready | Readiness (PostgreSQL + Redis; 200 or 503) |
| http://localhost:8080/nginx-health | Nginx internal health probe |

`GET /` redirects to `/fa`. The frontend's internal `GET /api/health` is only for the container healthcheck and is not exposed through Nginx (Nginx sends `/api/` to FastAPI).

`make dev` creates a local `.env` with mode `600` and random `POSTGRES_PASSWORD` / `JWT_SECRET` values when one does not exist. It never overwrites an existing `.env`. Plain `docker compose up --build --wait` also works once `.env` exists.

## Phase 2 auth and user API

All routes are under the same origin (`http://localhost:8080/api/v1`). Cookie-authenticated mutations require `X-CSRF-Token` matching the non-HttpOnly `mh_csrf` cookie (fetch one with `GET /auth/csrf`). `Authorization: Bearer <access-token>` skips CSRF and takes precedence over cookies.

| Method & path | Purpose |
| --- | --- |
| `GET /auth/csrf` | Issue/rotate the CSRF cookie and return its token |
| `POST /auth/register` | Create account + profile/preferences + session; sets `mh_access`, `mh_refresh`, `mh_csrf` cookies and returns user + CSRF token |
| `POST /auth/login` | Login by username or email (case-insensitive); generic failure message to avoid account enumeration |
| `POST /auth/refresh` | Rotate the refresh session; replaying a revoked refresh token revokes all active sessions for that user |
| `POST /auth/logout` | Revoke the current session (from refresh token, or access token when refresh is absent); clears cookies; idempotent |
| `GET /users/me` | Current user with profile and preferences (requires auth) |
| `PATCH /users/me/profile` | Update display name, bio, avatar/banner URLs, locale, visibility (cookie auth requires CSRF) |
| `PATCH /users/me/preferences` | Update locale, region, spoiler level, autoplay/reduced-motion/recommendation flags |
| `DELETE /users/me` | Verify current password, revoke all sessions, remove identities, anonymize user/profile/preferences, clear cookies |

Security defaults: Argon2id password hashes; HS256 access JWT (15 minutes, `iss=moviehub`, `aud=moviehub-api`) plus opaque refresh token (30 days) stored only as a SHA-256 hash in `auth_sessions`; `mh_access` (`Path=/`, HttpOnly), `mh_refresh` (`Path=/api/v1/auth`, HttpOnly), `mh_csrf` (`Path=/`, readable by JS); `SameSite=Lax` and `Secure` when `APP_ENV=production`. Redis fixed-window rate limits cover registration (by IP hash), login (by IP hash and identifier), and refresh (by IP hash) with `429 rate_limited` + `Retry-After`; keys are HMAC-SHA-256 digests, never raw IPs/identifiers. Audit rows (`audit_logs`) hash IPs with HMAC-SHA-256 and never store passwords, emails, raw tokens, or raw IPs.

Admin bootstrap uses the server-side CLI (no default admin password, no public endpoint):

```bash
docker compose exec -T backend python -m app.cli promote-admin <username-or-email>
```

It promotes only an existing active user, is idempotent, and writes an `admin.bootstrap_promoted` audit row.

## Phase 3 catalog API

Public read routes under `/api/v1` (no authentication required). Collection responses use the envelope `{"items": [...], "next_cursor": "<opaque>" | null}`.

| Method & path | Purpose |
| --- | --- |
| `GET /titles` | All canonical titles, ordered by popularity then id |
| `GET /titles/{identifier}` | Title detail by UUID or canonical/alias slug |
| `GET /titles/{identifier}/credits` | Title cast/crew credits (cast first, then crew by billing/department order) |
| `GET /titles/{identifier}/external-ratings` | Sourced ratings such as TMDB (separate from future user ratings) |
| `GET /titles/{identifier}/videos` | Official video references (e.g. YouTube trailers/clips) |
| `GET /movies`, `GET /movies/{identifier}` | Movie-only listings/detail; the detail route returns 404 for a TV show |
| `GET /tv-shows`, `GET /tv-shows/{identifier}` | TV-only listings/detail; the detail route returns 404 for a movie |
| `GET /tv-shows/{identifier}/seasons` | Seasons of a TV show ordered by season number |
| `GET /seasons/{season_id}`, `GET /seasons/{season_id}/episodes` | Season detail and episode list ordered by episode number |
| `GET /episodes/{episode_id}` | Episode detail by UUID |
| `GET /genres`, `GET /genres/{identifier}` | Genre list/detail by slug or UUID |
| `GET /people`, `GET /people/{identifier}` | People list/detail by UUID or slug, including aliases |
| `GET /people/{identifier}/credits` | Titles credited to a person |

Query parameters:

- `locale=fa|en` (default `fa`) selects the preferred translation. Fallback order is requested locale → original language when a translation exists → `en` → `fa` → any available translation → original source title; each response reports the `localized_locale` actually used. For people, the original name is the source fallback; genres fall back to slug; seasons/episodes fall back to English/numbered labels.
- `limit=1..100` (default `20`) and `cursor` implement keyset pagination. Cursors are opaque base64url JSON payloads tied to each endpoint's sort key; malformed, tampered, or cross-endpoint cursors return `400 invalid_cursor` and never expose SQL or internal values.
- Cache headers: successful catalog reads send `Cache-Control: public, max-age=60`. Errors use the uniform envelope with `Cache-Control: no-store`; missing resources return `404 not_found` and validation errors return `422 validation_error`.
- Merged alias rows redirect resolution to their canonical target; soft-deleted titles/people are excluded from listings and detail lookups.

TMDB sync configuration:

- Set `TMDB_API_KEY` in the server-side `.env`; it is passed only to backend/worker/scheduler containers and is never returned by an API, logged, or placed in frontend code. Optional tuning: `TMDB_BASE_URL`, `TMDB_IMAGE_BASE_URL`, `TMDB_TIMEOUT_SECONDS`, `TMDB_MAX_RETRIES`, `TMDB_RETRY_BACKOFF_SECONDS`, `TMDB_MIN_REQUEST_INTERVAL_SECONDS`, `TMDB_SYNC_PAGES`.
- Run a sync in the backend container (same service layer and code as the Celery task `catalog.sync_tmdb`):

```bash
docker compose exec -T backend python -m app.cli sync-catalog incremental
docker compose exec -T backend python -m app.cli sync-catalog full
docker compose exec -T backend python -m app.cli sync-catalog refresh
```

  `incremental` fetches one page of TMDB popular movies and TV shows; `full` fetches popular and top-rated lists up to `TMDB_SYNC_PAGES` pages; `refresh` re-fetches titles already linked by `title_external_ids`. Sync is idempotent per `(provider, media_type, external_id)`, updates titles in place, ingests en/fa/original translations where TMDB provides them, canonical TMDB genres, credits, official YouTube videos, and TV seasons/episodes. Each run is recorded in `catalog_sync_runs` with `succeeded`, `partial`, or `failed` status and sanitized error summaries.
- With no `TMDB_API_KEY`, the CLI and task return a `not_configured` result (CLI exit code `1`, stderr names `TMDB_API_KEY`), create no sync run, and store no synthetic data. Missing/failed provider calls do not wipe existing catalog rows.
- The adapter is covered by deterministic fixtures and HTTP-client unit tests; automated tests never call the live TMDB API (CI has no TMDB key). Live incremental sync was exercised manually against a developer-provided key stored only in the local git-ignored `.env` on 2026-12-28: the first run was `partial` (40 processed, 38 created, 2 failed by a subtype-flush ordering bug on new TV shows), the bug was fixed in `CatalogSyncService._sync_subtype` with a regression test, and retrying the 2 failed TV shows succeeded. The development catalog then held 40 titles, 397 seasons, 55,513 episodes, 1,407 people, 1,569 credits, and 1,097 videos; live API checks through Nginx returned localized search/detail data. Long-running daily/long shows make episode counts large and the first sync slow (~16 minutes).

## Phase 4 search and discovery API

All routes are public (`GET`, no authentication), live under `/api/v1`, return the paginated envelope `{"items": [...], "next_cursor": "<opaque>" | null}`, and send `Cache-Control: public, max-age=60` on success. Errors use the uniform envelope with `Cache-Control: no-store`.

| Method & path | Purpose |
| --- | --- |
| `GET /search` | Ranked title search (`q` required) with optional filters and sort allowlist |
| `GET /search/people` | Ranked person-name search (`q` required), excluding merged aliases |
| `GET /titles` | Browse all canonical titles with filters and sort allowlist |
| `GET /movies`, `GET /tv-shows` | Kind-specific browse with the same filters and sort allowlist |

Parameters:

- `q` (required on search endpoints; 1–200 characters): query text is normalized with the same rules in SQL and Python: NFKD decomposition, removal of combining marks/harakat/tatweel/ZWNJ/bidi controls, Arabic-to-Persian folding (`ي→ی`, `ك→ک`, `ة→ه`, `أ/إ/آ/ٱ→ا`, `ى/ئ→ی`, `ؤ→و`, `ء` removed), lowercasing, and whitespace collapse. Matching uses `simple`-configuration full-text search plus `pg_trgm` similarity and an exact normalized title match; ranking is computed in SQL on translations and original names with locale weights (`1.0` for translations in the requested locale, `0.7` for other translations; `1.0`/`0.7` for original titles depending on whether `original_language` matches the locale; fixed `0.8` for original person names) and a heavier weight for titles than overviews. Search uses OR token semantics. A query that normalizes to blank returns `200 {"items": [], "next_cursor": null}`. All query values are passed as bound parameters; `%`, `_`, backslashes, quotes, and punctuation are treated as data.
- `locale=fa|en` (default `fa`): controls localized fields, fallback order, and ranking weights. Search ranking considers translations in every locale (translations in the requested locale get full weight, others 0.7); display still follows the Phase 3 fallback chain and reports `localized_locale`.
- Browse/search filters (all optional): `kind=movie|tv_show` (`/search` and `/titles`; `/movies` and `/tv-shows` fix the kind), `genre=<slug-or-uuid>` (unknown identifiers produce an empty page), `year_from`/`year_to` (`1870–2100`, inclusive against `first_release_date`; undated titles are excluded when either bound is set; `year_from > year_to` returns `422 validation_error` with a `query.year_from` detail), `min_rating` (`0–10`, inclusive), `language=<2–10 letter code, case-insensitive>` (matches `titles.original_language`). Streaming-availability filtering is deferred to Phase 6, when `streaming_sources` exists.
- Search `sort`: `relevance` (default; score desc then id desc), `popularity`, `rating` (vote average desc, vote count desc), `release_date` (newest first, null dates last). Browse `sort`: `popularity` (default), `rating`, `release_date`. Unknown values fail validation (`422`).
- `limit=1..100` (default `20`) and `cursor` use opaque keyset cursors. Every cursor payload carries a context fingerprint (`f`) binding it to query normalization, locale, filters, kind, and sort; editing query/filter/sort/locale, reusing a cursor across endpoints, dropping `f`, or tampering returns `400 invalid_cursor`. Cursors remain stable when new rows are inserted after the first page. Search relevance cursors carry the rounded rank and id; browse cursors carry the sort key tuple and id.
- Search matching uses materialized match CTEs in PostgreSQL so the grouped text-scoring work runs once per request instead of being inlined and rescanned for every outer title/person row. A 60-request, six-shape p95 latency budget test with 408 titles passes under one second (`tests/integration/test_catalog_search.py`).

Example:

```bash
curl 'http://localhost:8080/api/v1/search?q=هوش%20مصنوعی&locale=fa&limit=20'
curl 'http://localhost:8080/api/v1/search?q=star&locale=en&year_from=2000&min_rating=7&sort=rating'
curl 'http://localhost:8080/api/v1/movies?genre=drama&language=en&sort=popularity&limit=10'
```

Phase 4 added no backend dependencies and no new tables; the development database was migrated to `0003_search_indexes` via `make migrate`. `/api/v1/search` and `/api/v1/search/people` return empty pages on a catalog without synced rows.

## Phase 5 frontend

Next.js 16 App Router product UI, Persian-first (RTL default) and English (LTR). No backend changes, migrations, environment variables, or new dependencies were introduced in Phase 5.

Routes (all under `/[locale]`, where `locale` is `fa` or `en`; unknown locales return 404):

| Route | Purpose |
| --- | --- |
| `/fa`, `/en` | Home page: hero quick search, primary CTAs, popular/trending movie and TV rails, honest empty-catalog state |
| `/search` | URL-synced browse, title search, and people search with validated filters, sort allowlists, pagination, and scope switching (`type=people`) |
| `/titles/[identifier]` | Movie/TV detail: overview, genres, ratings, cast/crew, official videos, TV seasons with lazy episode loading, ratings sources, where-to-watch offers (Phase 6) or the honest playback-unavailable notice |
| `/people/[identifier]` | Person detail: biography, details, paginated credits with title links and roles |
| `/status` | Service-readiness diagnostics (the Phase 1 readiness panel is folded into this route) |

Behavior and guardrails:

- **Data access:** browser code calls relative `/api/v1/...` paths through `src/lib/api/client.ts` (envelope-aware `ApiError`, `AbortSignal` timeout support) with Zod response schemas in `src/lib/api/schemas.ts` and TanStack Query hooks in `src/lib/api/hooks.ts`. Query keys include locale and all active filters/cursors; query errors are classified (`not_found`, `validation`, `invalid_cursor`, `unavailable`) and only network/5xx failures retry. Locale negotiation passes `locale=fa|en` to every catalog request.
- **URL as state:** search/discovery parses and validates URL search params (`src/lib/search-params.ts`), preserves invalid values only to report clear per-field messages, suppresses fetches when filters are invalid, resets to clean URLs, and keeps the locale switch path+query intact.
- **Honest states:** loading skeletons, explicit empty states (`catalog-empty`, `search-empty`, `people-empty`, `people-query-empty`), request errors with retry, and `not_found` pages. When the development catalog is empty, live pages show empty states; when a sync has populated it, the same pages render real rows instead. Neither case fabricates data. Title availability (Phase 6) renders permitted where-to-watch offers when the API returns them; when none exist, it shows the "no authorized provider" panel explaining that MovieHub does not scrape, host, proxy, or bypass DRM.
- **Safe media and links:** `MediaImage` renders external images only from the configured TMDB image hosts; other sources degrade to a placeholder. External video links accept only official YouTube references and unsafe/other external links are not rendered; all external links use `rel="noopener noreferrer"`. No provider credentials, secrets, or TMDB API keys exist in frontend code (the browser never calls TMDB).
- **Localization and accessibility:** every visible string comes from `src/messages/fa.json` / `en.json`; `<html lang dir>` is set per locale; layout uses CSS logical properties so RTL/LTR mirror correctly; skip link, banner/main/contentinfo landmarks, single `h1`, labeled form controls, visible focus styles, and `aria-current` navigation state. Background media respects `prefers-reduced-motion`.
- **TMDB attribution:** the exact text "This product uses the TMDB API but is not endorsed or certified by TMDB." is rendered in the footer on every page in both locales.

## Phase 6 streaming availability and subtitles

Public read endpoints under `/api/v1` (no authentication, `Cache-Control: public, max-age=60` on success; errors use the standard envelope with `no-store`). Full contract details and rights-policy rules are in [docs/architecture.md](docs/architecture.md) section 8 and the OpenAPI docs at `/api/docs`.

| Method & path | Purpose |
| --- | --- |
| `GET /titles/{identifier}/availability` | Where-to-watch offers for a title (`identifier` is UUID or slug) |
| `GET /titles/{identifier}/subtitles` | Authorized subtitle metadata for a title (or one episode) |

Availability parameters and behavior:

- `region` (`^[A-Z]{2}$`, default `STREAMING_REGIONS` → `US`), `offer_type` (`flatrate|rent|buy|free|ads`), `quality` (`sd|hd|uhd|unknown`), and optional `season_id` / `episode_id` (TV only; specifying both returns `422 validation_error`). Unknown titles/seasons/episodes return `404 not_found`.
- Results include only active providers, active sources inside their `available_from`/`available_to` window, sources whose deep link passes the server-side HTTPS allowlist, and offers the playback policy marks playable. Items are ordered by provider name, offer type, quality, and source id.
- Response: `{title_id, region, items:[{id, provider:{id,slug,name,logo_url,homepage_url,integration_type}, region, offer_type, quality, deep_link_url, available_from, available_to, last_verified_at, playback:{mode, playable, embed_allowed, watch_party_allowed, session_required}}]}`. `deep_link_url` is `null` unless validated. There is no embedded player: this API returns availability metadata and validated external deep links only.
- Subtitle response: `{title_id, items:[{id,title_id,episode_id,language,label,format,source,is_forced,is_sdh}]}` for `provider`/`licensed` rows on the configured subtitle host allowlist; `source_url` is never returned. The default subtitle allowlist is empty, so the endpoint returns an empty list until an operator configures authorized hosts.

Rights policy (server-side, default deny):

- `deep_link` and `manual` providers are playable only as external links to a validated deep link (`embed_allowed=false`). `watch_party_allowed` requires both `streaming_providers.watch_party_allowed` and the provider slug in `STREAMING_WATCH_PARTY_ALLOWED_SLUGS` (default empty).
- `partner_api` providers are hidden/unplayable unless a server-side partner adapter is registered in `PartnerAdapterRegistry` and configured (`is_configured(settings)`). Embedding and session minting additionally require `adapter.embed_enabled` / `adapter.session_required`. No partner adapters ship in this repository, so partner providers are disabled by default; add an adapter under `backend/app/integrations/streaming/` and register it server-side to enable one. Unknown integration types fail closed.
- MovieHub never scrapes streaming sites, proxies or re-encodes protected video, or bypasses DRM. Any playback session/token required by a future partner is minted server-side by the adapter after policy checks.

Ingestion (TMDB watch providers, `deep_link` providers only; needs `TMDB_API_KEY`):

```bash
docker compose exec -T backend python -m app.cli sync-availability
docker compose exec -T backend python -m app.cli sync-availability --regions us,ir
```

- Reads availability for catalog titles already linked to the configured metadata provider in `STREAMING_REGIONS`, consumes only `flatrate`/`rent`/`buy`/`free`/`ads` offers, rejects invalid/evil deep links (sanitized partial error), skips inactive and non-`deep_link` providers, deactivates stale active title-level sources for the requested regions, upserts providers/sources idempotently, and preserves provider policy flags. Without `TMDB_API_KEY` it reports `not_configured` (CLI exit 1, stderr names `TMDB_API_KEY`) and stores nothing. The same logic runs as the Celery task `streaming.sync_availability`.
- Writes go through `StreamingService` (`ensure_provider`, `add_source`, `create_subtitle`), which enforces service invariants and refuses to attach sources to inactive providers or unconfigured `partner_api` providers.

Configuration (all optional; see `.env.example`):

| Variable | Default | Purpose |
| --- | --- | --- |
| `STREAMING_REGIONS` | `US` | Comma-separated uppercase ISO 3166-1 alpha-2 regions for ingestion and the default availability region |
| `STREAMING_ALLOWED_DEEP_LINK_HOSTS` | `www.themoviedb.org` | Comma-separated host allowlist for outbound availability deep links |
| `STREAMING_ALLOWED_SUBTITLE_HOSTS` | empty (default deny) | Comma-separated host allowlist for `provider`/`licensed` subtitle URLs |
| `STREAMING_WATCH_PARTY_ALLOWED_SLUGS` | empty (default deny) | Comma-separated provider slugs permitted for watch-party playback together with `watch_party_allowed` |

The development database is migrated to `0004_streaming`. With no availability rows (no `sync-availability` run) the title page shows the honest unavailable panel; with rows from permitted `deep_link` providers it lists them with safe external links and the disclaimer that MovieHub does not host or stream video.

## Services

| Compose service | Image / build | Healthcheck | Notes |
| --- | --- | --- | --- |
| `postgres` | `infra/postgres/Dockerfile` (`postgres:17-bookworm` + init script) | `pg_isready` | Creates `moviehub_test` on first initialization; UTC |
| `redis` | `redis:7.4-alpine` | `redis-cli ping` | AOF everysec; internal only |
| `backend` | `backend/Dockerfile`, target `dev` | `/health/live` via Python `urllib` | Request-scoped DB/Redis clients; never runs migrations |
| `worker` | `backend/Dockerfile`, target `dev` | Celery `inspect ping` | `--pool=solo --concurrency=1`; `system.ping`, `catalog.sync_tmdb`, and `streaming.sync_availability` tasks |
| `scheduler` | `backend/Dockerfile`, target `dev` | `/proc/1/cmdline` contains `celery.*beat` | Beat schedule empty so far |
| `frontend` | `frontend/Dockerfile`, target `dev` | internal `/api/health` on port 3000 | Next.js dev server |
| `nginx` | `infra/nginx/Dockerfile` (`nginx:1.30.9-alpine`) | `/nginx-health` | Publishes `${NGINX_PORT:-8080}:80`; resolves upstreams via Docker DNS |
| `migrate` (`tools` profile) | `backend/Dockerfile`, target `dev` | — | One-shot `alembic upgrade head`; includes revisions `0001_identity_audit` through `0004_streaming` |
| `e2e` (`tools` profile) | `frontend/Dockerfile.e2e` | — | Playwright 1.66.1 tool image with bundled browsers; not an application image |

PostgreSQL and Redis are not published to the host. Use `docker compose exec postgres psql -U moviehub -d moviehub` or a temporary port-forward if needed.

## Make targets

| Target | What it does |
| --- | --- |
| `make dev` | Runs `scripts/dev.sh`: validates Docker, creates `.env` if missing, `docker compose up --build --detach --wait`, checks `/health/ready`, prints URLs |
| `make down` | Stops and removes containers and the network; named data volumes are kept |
| `make logs` | Follows logs from all services |
| `make ps` | Shows all containers and health state |
| `make migrate` | Runs the one-shot Alembic service (`alembic upgrade head`, revisions `0001_identity_audit` through `0004_streaming`) |
| `make check` | Ruff format check, Ruff lint, mypy (backend) and ESLint, `tsc --noEmit` (frontend) in rebuilt containers |
| `make test` | Backend pytest (unit + real-stack integration) and frontend Vitest in rebuilt containers; requires the stack running |
| `make test-e2e` | Playwright E2E specs (shell, search/discovery, catalog detail flows) through Nginx in the dedicated `e2e` tool container |
| `make verify` | Runs `scripts/verify.sh` against the running stack through `http://localhost:8080` |
| `make build-prod` | Builds production image targets `moviehub-backend:prod` and `moviehub-frontend:prod` |

## Environment variables

`.env.example` is the committed template; `.env` is local-only, generated by `make dev`, mode `600`, and ignored by git and Docker build contexts. Never put real secrets in `.env.example`.

| Variable | Default / source | Purpose |
| --- | --- | --- |
| `POSTGRES_USER` | `moviehub` | PostgreSQL role and database owner |
| `POSTGRES_PASSWORD` | blank in example; generated hex by `make dev` | Required. Embedded in connection URLs, so use URL-safe characters |
| `POSTGRES_DB` | `moviehub` | Primary database; the init script also creates `${POSTGRES_DB}_test` |
| `JWT_SECRET` | blank in example; generated hex by `make dev` | Required server-side signing secret (≥ 32 chars); signs access JWTs and keys HMACs for IP hashes and rate-limit keys |
| `LOG_LEVEL` | `INFO` | Backend/worker/scheduler log level |
| `CORS_ALLOWED_ORIGINS` | empty | Comma-separated explicit origins; wildcard `*` is rejected. Same-origin traffic through Nginx needs no CORS entry |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1,nginx,testserver` | Comma-separated Host allowlist; `*` and empty lists are rejected |
| `NGINX_PORT` | `8080` | Host port published by Nginx |
| `ACCESS_TOKEN_TTL_SECONDS`, `REFRESH_TOKEN_TTL_SECONDS` | `900`, `2592000` (commented defaults) | Access JWT / refresh session lifetimes; bounds enforced by settings |
| `AUTH_RATE_LIMIT_ENABLED` | `true` (commented default) | Enable Redis rate limiting for auth endpoints |
| `AUTH_LOGIN_MAX_ATTEMPTS`, `AUTH_LOGIN_WINDOW_SECONDS` | `10`, `900` | Login limits per IP hash and per normalized identifier |
| `AUTH_REGISTER_MAX_ATTEMPTS`, `AUTH_REGISTER_WINDOW_SECONDS` | `5`, `3600` | Registration limit per IP hash |
| `AUTH_REFRESH_MAX_ATTEMPTS`, `AUTH_REFRESH_WINDOW_SECONDS` | `60`, `300` | Refresh limit per IP hash |
| `TMDB_API_KEY` | blank/commented | Optional server-side TMDB API key; needed only for live catalog sync. Blank means `not_configured` |
| `TMDB_BASE_URL`, `TMDB_IMAGE_BASE_URL` | `https://api.themoviedb.org/3`, `https://image.tmdb.org/t/p` | Validated http/https base URLs (no credentials/query/fragment) |
| `TMDB_TIMEOUT_SECONDS`, `TMDB_MAX_RETRIES`, `TMDB_RETRY_BACKOFF_SECONDS`, `TMDB_MIN_REQUEST_INTERVAL_SECONDS` | `10`, `3`, `0.5`, `0.05` (commented defaults) | Provider HTTP timeout, retry count for 429/5xx/network errors, exponential backoff base, minimum spacing between requests |
| `TMDB_SYNC_PAGES` | `1` (commented default) | Pages per TMDB list for `full` sync (1–20); `incremental` uses one page |
| `STREAMING_REGIONS` | `US` (commented default) | Comma-separated uppercase ISO 3166-1 alpha-2 regions for availability ingestion and the default availability region |
| `STREAMING_ALLOWED_DEEP_LINK_HOSTS` | `www.themoviedb.org` (commented default) | Host allowlist for outbound availability deep links |
| `STREAMING_ALLOWED_SUBTITLE_HOSTS` | empty (commented default) | Host allowlist for `provider`/`licensed` subtitle URLs; empty means default deny |
| `STREAMING_WATCH_PARTY_ALLOWED_SLUGS` | empty (commented default) | Provider slugs permitted for watch-party playback (combined with `watch_party_allowed`) |
| `TELEGRAM_BOT_TOKEN` | commented out | Reserved for Phase 12; not loaded yet |

Compose supplies derived, non-secret application settings to containers: `APP_ENV=development`, `DATABASE_URL` (PostgreSQL logical database `moviehub`), `TEST_DATABASE_URL` (`moviehub_test`), `REDIS_URL` (`/0` cache/rate-limit state), `TEST_REDIS_URL` (`/15`), `CELERY_BROKER_URL` (`/1`), `CELERY_RESULT_BACKEND` (`/2`), the TMDB and streaming settings above, and `NO_PROXY` for internal hosts. Secrets are passed as individual environment entries, never by mounting `.env` or baking it into images.

No third-party API key is required to start the stack, run tests, or serve the catalog API; only live TMDB sync needs `TMDB_API_KEY`. Production mode enforces stronger guards (no docs, no wildcard hosts/CORS, explicit allowlists); see `backend/app/core/config.py` and its tests.

## Repository layout

```text
backend/                 FastAPI app, tests, Alembic config, Dockerfile
  app/
    main.py              application factory
    cli.py               server-side CLI (`promote-admin`, `sync-catalog`, `sync-availability`)
    core/                config, logging, middleware, errors, UTC helper
    api/                 health router and /api/v1 router mount
    db/                  declarative base/mixins, async session factory, engine, Redis client
    integrations/
      provider.py        normalized catalog provider dataclasses, protocol, errors
      streaming/         partner playback adapter protocol, registry, errors (no partner adapters ship)
      tmdb/              HTTP client (rate limit/retries), payload mapping, TMDB provider adapter
    modules/
      auth/              security, cookies, rate limiting, sessions, dependencies, router
      users/             models, schemas, repository, service, router
      audit/             audit model and repository
      catalog/           models, schemas, pagination/cursors, search, repository, service, sync, router
      streaming/         provider/source/subtitle models, links, policy, repository, service, sync, router
    services/readiness.py  readiness probing
    worker/              Celery app, ping task, catalog sync task, streaming availability sync task
  migrations/            Alembic environment + versions/0001_identity_audit.py .. 0004_streaming.py
  tests/                 unit tests and integration/ real-stack tests (auth, users, catalog, search, streaming, CLI, migrations)
frontend/                Next.js app, tests, Playwright E2E, Dockerfiles
  src/app/[locale]/      home, search, titles/[identifier], people/[identifier], status
  src/app/api/health/    internal container health route
  src/components/        layout shell, home/catalog/search/title/person components (incl. title availability), UI primitives
  src/i18n/, messages/   locale config and fa/en message catalogs
  src/lib/api/           typed fetch client, Zod schemas, error classification, TanStack Query hooks
  src/lib/               routes, search-param validation, formatting, URL/image allowlists
  e2e/                   Playwright specs (foundation, search, catalog)
  vitest.config.mts, playwright.config.ts
infra/
  nginx/                 reverse proxy image and config
  postgres/              PostgreSQL image with test-DB init script
scripts/dev.sh           idempotent bootstrap and startup
scripts/verify.sh        running-stack verification
docs/                    architecture.md, database.md, roadmap.md
.github/workflows/ci.yml GitHub Actions foundation job
docker-compose.yml, Makefile, .env.example
```

## Development workflow note: images bake the source

Compose deliberately has **no host bind mounts** for source code. On the development machine used for Phase 1 (macOS), Docker Desktop could not create bind mounts under `~/Desktop` (`mkdir /host_mnt/Users/.../Desktop: operation not permitted`), so the development images copy the source at build time. Consequences:

- There is **no live reload** for backend or frontend source edits. After editing code, run `make dev` (or `docker compose up --build -d <service>`) to rebuild and restart. `make check`, `make test`, and `make test-e2e` rebuild the relevant image before running.
- The database and Redis still use named volumes, so their data persists across rebuilds and `make down`.
- If you later reintroduce bind mounts on another host, verify Docker Desktop file-sharing permissions first; the Compose file and `.dockerignore` files are otherwise standard.

## Testing and quality gates

Run the stack first (`make dev` + `make migrate`), then:

```bash
make check       # backend: ruff format --check, ruff check, mypy; frontend: eslint, tsc
make test        # backend: pytest (unit + integration); frontend: vitest
make test-e2e    # Playwright smoke via Nginx from the e2e tool image
make verify      # HTTP + container health checks
```

- Backend tests (**271 passing**: 206 unit + 65 real-stack integration; 1 accepted Starlette/httpx deprecation warning) include:
  - Phase 1/2 coverage: settings validation, health/readiness, error envelopes/request IDs, password/JWT/cookie/CSRF, rate limits with hashed keys, profile/preferences, account deletion, audit privacy, admin CLI, `system.ping` round trip, and migration downgrade-to-base + upgrade-to-head.
  - Phase 3 unit coverage: TMDB HTTP client URL/header/query construction, retries/backoff/`Retry-After`/minimum interval, 404/401/403/malformed-body handling, sanitized errors, payload mapping (movie/TV normalization, translations, genre dedupe, credits filtering, official YouTube videos, season/episode fa merge and fallbacks), provider request paths/params, TMDB settings validation/bounds, and Celery task validation/dispatch.
  - Phase 3 integration coverage against real PostgreSQL `moviehub_test`: migration assertions for catalog tables/constraints/indexes; idempotent full/incremental/refresh sync with a deterministic fake provider (no duplicate titles, merge alias resolution, seasons/episodes, ratings, videos, error sanitization, partial/failed statuses, `already_running` guard, and a regression case where a new TV show reuses only existing genres/people so its subtype row must be flushed before seasons insert); catalog API pagination across all pages, localization fallback values, kind-specific routes, alias/soft-delete handling, not-found/`invalid_cursor`/`validation_error` envelopes, and CLI missing-key behavior (`not_configured`, exit 1, no rows written).
  - Phase 4 unit coverage (`tests/test_catalog_search.py`): Persian/Arabic/diacritic/ZWNJ/tatweel/Latin normalization cases; deterministic, order-independent, context-sensitive cursor fingerprints; fingerprint rejection of missing/mismatched/uppercase/non-string values; strict cursor ISO date parsing and non-finite decimal rejection; cursor helper shape validation.
  - Phase 4 integration coverage (`tests/integration/test_catalog_search.py`) against real PostgreSQL `moviehub_test`: SQL-vs-Python normalization parity; relevance ranking with locale weights, exact-title boosts, overview-only matches and Persian searches; fallback localization; empty/blank/injection-like queries (`' OR 1=1; --`, `%`, `_`, `\`); filter combinations, inclusive boundaries, undated-title handling, sorts across full pages, and validation envelopes including custom year-range details; cursor fingerprint binding across sort/filter/kind/locale/query plus handcrafted/malformed cursor rejection; cursor stability under higher-ranked inserts for browse and search; exclusion of soft-deleted/merged titles and merged people; people search localization and cursor binding; public read-only authorization (no auth required, POST returns `405`); and a 60-request p95 latency budget over 408 seeded titles with materialized match CTEs.
  - Phase 6 unit coverage (`tests/test_streaming_policy.py`): strict HTTPS/allowlisted-host URL validation (`allowed_https_url`, `https_url`, open-redirect/credentials/fragment/port/control-char/size/path rejections), default-deny playback policy resolution for `deep_link`/`manual`/`partner_api`/unknown integration types, watch-party DB flag + settings allowlist + adapter permission gates, partner adapter registry/config/session creation, streaming settings defaults/bounds, and Celery `streaming.sync_availability` task validation/dispatch.
  - Phase 6 integration coverage (`tests/integration/test_streaming_sync.py` and `test_streaming_api.py`, plus updated `test_migrations.py`): migration tables/constraints/indexes; availability filtering by region/offer/quality/availability window/inactive rows, query validation envelopes, TV season/episode targeting, default-deny rights policy and watch-party allowlist, partner API hidden without registered configured adapter and permitted/session flags with a fixture adapter, subtitle row-level licensing and host allowlist (no `source_url`), service invariants/idempotent upserts, DB CHECK/unique constraint rejections, cascade/restrict FKs, idempotent ingestion with stale deactivation and policy-flag preservation, invalid deep-link rejection (`partial` status), inactive/non-`deep_link` provider skipping, per-title failure isolation, region overrides, and missing-key CLI/task not-configured behavior.
- Frontend unit/component tests (**14 files, 97 passing**; Vitest + Testing Library + jsdom) cover locale config; API client URL building, envelopes, schema mismatch, network/abort errors; error classification and retry policy; formatting and number/rating interpolation; URL/image allowlists (including `safeHttpsUrl`); route helpers; search-param parse/serialize/validate/describe (16 cases); title card (including untrusted image suppression); home experience (loading, empty, populated, per-rail error/retry); search experience (empty states, invalid form/URL filters, submit/reset URL sync, people scope, pagination errors, genres error/retry); title detail (loading, movie/TV, official-only videos, unsafe rating-link suppression, lazy season episodes, permitted where-to-watch offers with safe link attributes and watch-party copy, unsafe/non-playable suppression, availability loading/empty/error retry, not-found, error retry); person detail (bio/credits/pagination/fallbacks/not-found/error); header navigation, locale switch path+query preservation; and readiness panel states (ready, degraded 503, unreachable, invalid payload, retry recovery).
- E2E tests (**21 passing**; 3 specs) run through Nginx in Chromium from `mcr.microsoft.com/playwright:v1.66.1-noble`. Real-backend specs adapt to either an empty or populated development catalog via `e2e/helpers.ts` (`waitForCatalogSettled`, `waitForSearchSettled`, `waitForPeopleSettled`), asserting the honest empty state when there are no rows and visible cards with no empty-state notice when there are. They cover `/` → `/fa` redirect, both locale shells, landmarks/skip link, exact TMDB attribution, home catalog honesty, home quick search → search page, `/fa/status` and `/en/status` live readiness (`/health/ready` 200), search controls/labels, invalid form and URL filters, Reset all, people scope and scope switching, locale switch preserving path+query, responsive no-overflow/no-single-h1/labeled controls at 1280×800 and 390×844, and unknown title/person 404 states through real API envelopes. Route-mocked API fixture specs cover populated home rails, movie detail (credits, official video filtering, unsafe link suppression, permitted fixture where-to-watch offer with `noopener noreferrer` and watch-party copy, suppression of unsafe `javascript:` and non-playable `partner_api` offers), TV seasons lazy episodes and the honest playback-unavailable state when availability is empty, person detail, search pagination with `next_cursor`, and people result cards. The suite was rerun after a live sync populated the development catalog (21 passed) as well as before (21 passed on the empty catalog), and again after Phase 6 (21 passed).
- Production targets build locally with `make build-prod`; they run as non-root `app` (uid 1001). Production TLS/deployment is Phase 13.

The GitHub Actions workflow `.github/workflows/ci.yml` runs the same targets on `ubuntu-latest` for pushes to `main` and pull requests. Confirmed remote runs: Phase 1 `main` [run 52249304563](https://github.com/D-A-R-93/MovieHub/actions/runs/52249304563), Phase 2 commit `8928e1d` [run 52260440042](https://github.com/D-A-R-93/MovieHub/actions/runs/52260440042), Phase 3 commit `f3e18b6` [run 52280070874](https://github.com/D-A-R-93/MovieHub/actions/runs/52280070874), and Phase 4 commit `125bcfb` [run 52290961615](https://github.com/D-A-R-93/MovieHub/actions/runs/52290961615) all completed with conclusion `success`. Phase 5 (including the live-sync bug fix, test-fixture isolation, and E2E catalog-state updates) was committed and pushed as `1c79fad` ([run 52304677891](https://github.com/D-A-R-93/MovieHub/actions/runs/52304677891)), and Phase 6 was pushed as `2923217` ([run 52313372948](https://github.com/D-A-R-93/MovieHub/actions/runs/52313372948)); both runs failed in the Playwright step because fresh CI volumes had no schema (`make dev` intentionally does not migrate, and `scripts/verify.sh` did not exercise a DB-backed API route). Fix commit `fc84db4` adds a `make migrate` CI step and a catalog API check to `scripts/verify.sh`; its [run 52317085345](https://github.com/D-A-R-93/MovieHub/actions/runs/52317085345) completed with conclusion `success`. The developer-provided TMDB key exists only in the local git-ignored `.env` (mode 600) and is not in the repository.

## Troubleshooting

| Symptom | Cause / fix |
| --- | --- |
| `The Docker daemon is not reachable` | Start Docker Desktop / the Docker service and confirm `docker info` succeeds. |
| Image pulls fail with Docker Hub token timeouts | Transient registry/network issue; re-run `make dev`. |
| First `make test-e2e` takes a long time | It pulls the multi-GB Playwright base image from MCR; later runs use the cached image. The build avoids Playwright's separate browser CDN, whose downloads can be geo-blocked. |
| Port 8080 already in use | Set `NGINX_PORT` in `.env` (e.g. `8090`), run `make dev`, and use `http://localhost:8090` (or `BASE_URL=http://localhost:8090 make verify`). |
| `/health/ready` returns 503 while `/health/live` returns 200 | Expected when PostgreSQL or Redis is deliberately stopped or still starting. Check `docker compose ps`, `make logs`, and dependency health; backend stays up because its Compose healthcheck uses liveness. The response names only which component is `unavailable`. |
| Catalog API returns empty pages after `make migrate` | Expected without a completed sync: no seed/fake catalog data is shipped. Configure `TMDB_API_KEY`, recreate backend/worker so they see it, then run `sync-catalog`. |
| `sync-catalog` or `sync-availability` exits 1 with "not configured" | `TMDB_API_KEY` is missing/blank or the container was not recreated after editing `.env`. Set it server-side and run `docker compose up -d --force-recreate backend worker scheduler`. |
| Title pages show "Playback is not connected yet" | Expected without availability rows for the title/region, or when every row is disallowed by policy (inactive provider, expired window, disabled watch-party/partner integration, invalid/unallowlisted link). Run `sync-availability` with `TMDB_API_KEY` configured; no fake offers are shipped. |
| Subtitles endpoint returns an empty list | Expected by default: the subtitle host allowlist (`STREAMING_ALLOWED_SUBTITLE_HOSTS`) is empty and no subtitle rows are seeded. Add authorized licensed/provider rows and configure the allowlist server-side. |
| Code edits do not appear | Dev images bake source (see above); run `make dev` or rebuild the service. |
| Need a completely clean local state | `docker compose --profile tools down -v` **deletes the local PostgreSQL and Redis volumes**. Not run during Phases 3–6 verification; run it only when a reset is intended. |
| Tests fail with a database/Redis guard error | Tests only connect to `*_test` databases and Redis DB 15. Check `.env` and `TEST_DATABASE_URL` / `TEST_REDIS_URL` rather than pointing tests at dev data. |
| `make down` then `make dev` loses nothing | `make down` keeps named volumes. Only `down -v` removes data. |

## Known limitations in Phases 0–6

- Embedded playback, partner playback sessions, Watch Party rooms, watchlists/history, recommendations, social features, admin UI, and Telegram are not implemented yet. `user_favorites`/favorite-genre/person tables exist from revision `0002_catalog`, but their personalization APIs arrive later.
- The frontend has no auth/account screens yet; Phase 2 auth APIs are JSON endpoints exercised by backend tests and curl. Catalog/search/detail pages are public. There is no client-side user library or personalized feed.
- Phase 6 streaming is availability-only and default-denied: title detail shows permitted "where to watch" deep links (validated server-side and with `safeHttpsUrl`, opened in a new tab with `noopener noreferrer`) or the honest playback-unavailable panel. MovieHub does not host, proxy, embed, scrape, or circumvent DRM for any stream. No partner `partner_api` adapters ship, so partner playback/session paths stay unavailable until an operator registers and configures one server-side.
- Watch Party is not implemented; `watch_party_allowed` is a stored/displayed eligibility flag gated by the DB flag, the `STREAMING_WATCH_PARTY_ALLOWED_SLUGS` allowlist, and adapter permission. Subtitles are metadata-only (`GET /api/v1/titles/{identifier}/subtitles`), never return `source_url`, and default-deny via an empty host allowlist. There is no streaming-availability filter in catalog/search yet; official YouTube video references remain external links only, not embedded playback of full titles.
- Streaming availability ingestion runs through `sync-availability` (TMDB watch-provider boundary) for `deep_link` providers only, per-title isolated; live TMDB watch-provider ingestion has not been run (only deterministic fixture tests), and there is no scheduled incremental run or stale-source purge beyond per-region title-level deactivation.
- No seed or fake catalog rows are shipped: the development catalog is empty without `TMDB_API_KEY` and a completed sync, and populated only where a developer has run live sync (the local development database currently holds 40 live-synced TMDB titles). Real-backend E2E specs adapt to whichever state exists; populated home rails, title/TV/person detail, cursor pagination, and availability offers are also verified deterministically with Playwright route-mocked API fixtures and Vitest component fixtures using permitted fixture providers only.
- Accessibility is verified by structural/label/landmark/focus/RTL assertions and responsive E2E checks; no automated axe-core or Lighthouse audit dependency has been added (adding one requires an explicit dependency decision). Contrast and focus styling are implemented by design tokens but not machine-audited.
- Phase 4 search uses PostgreSQL full-text/trigram indexes with `simple` configuration and an immutable SQL normalizer mirrored in Python; ranking is lexical plus trigram similarity, with no stemming, synonyms, keywords/moods, or separate search engine. The p95 query budget is measured on a deterministic 408-title seed fixture (not a production-scale corpus); query matching uses OR token semantics across `websearch_to_tsquery` output. There is no shared Redis cache for catalog/search pages beyond the existing 60-second HTTP `Cache-Control` header.
- People search covers names only (no biography search), and standalone person biographies/translations are still not synced from TMDB (person detail falls back to stored fields and shows a no-biography message).
- Phase 3 catalog sync covers TMDB only and syncs movie/TV metadata, genres, credits, official YouTube video references, and seasons/episodes. It does not ingest TMDB person biographies/translations (people are created from credits and can carry manual translations), episode-level credits, keywords, images beyond stored poster/backdrop/profile paths, or streaming availability (availability is ingested separately by `sync-availability`, default-denied, and deep-link only).
- Automated tests do not call the live TMDB API (CI has no key); the adapter is tested with deterministic fixtures and the HTTP client with unit tests, and error messages are sanitized (no API key or provider payload dumps). Live TMDB incremental sync was exercised manually on 2026-12-28 with a developer-provided key stored only in the local `.env`: 40 titles (38 in the first `partial` run + 2 retried after fixing the subtype-flush bug) produced 397 seasons, 55,513 episodes, 1,407 people, 1,569 credits, and 1,097 videos. Long-running daily/long shows (e.g. 75-season news programs) dominate episode counts and make the first sync slow (~16 minutes), and non-Latin original titles without a transliterated name can fall back to generic slugs such as `title-tv-<tmdb id>`. Live search/detail responses were checked through Nginx in English and Persian.
- Catalog sync processes titles individually and has no configurable cap on seasons/episodes per title; a production sync needs batching/tuning and scheduled incremental runs (Phase 11/13 operational work).
- TMDB attribution ("This product uses the TMDB API but is not endorsed or certified by TMDB.") must remain visible wherever TMDB data is displayed; it is currently rendered in the footer of every page in both locales and asserted by `make verify` and Playwright tests. If a future UI surface drops the shared footer, it must render the attribution itself.
- Refresh tokens are opaque per-session credentials (not classic JWT refresh tokens); this is intentional so reuse detection and server-side revocation are authoritative.
- Local environment is HTTP only on `localhost:8080`, so cookies are not `Secure` locally (they are `Secure` when `APP_ENV=production`); TLS/HSTS and production deployment hardening are Phase 13.
- No email verification, password-reset, OAuth, or Telegram identity flows yet (email verification field exists; OAuth/Telegram arrive in later phases).
- No live reload in local Compose because source is baked into images (macOS Desktop bind-mount restriction).
- Celery worker is intentionally single-concurrency; beat has no schedule yet. Catalog sync is currently triggered manually via CLI/Celery task.
- Tooling warnings accepted so far: ESLint 9 emits an upstream deprecation warning (ESLint 10 is not yet compatible with `eslint-config-next` plugin peers); Starlette's `TestClient` emits a deprecation warning about `httpx` (migrating to `httpx2` requires an explicit dependency decision).
- Postgres/Redis are internal-only; there is no published port for GUI clients by default.

## Phase 7 starting point

Phase 6 is implemented and verified locally: revision `0004_streaming` (`streaming_providers`, `streaming_sources`, `subtitles`), server-side link validation/policy/partner adapter interface, `sync-availability` ingestion, availability/subtitle endpoints, title-detail where-to-watch UI, and 271 backend + 97 frontend + 21 E2E passing tests. Phase 5 was committed and pushed as `1c79fad`; Phase 6 was committed and pushed as `2923217`, with CI passing on the follow-up fix commit `fc84db4` ([run 52317085345](https://github.com/D-A-R-93/MovieHub/actions/runs/52317085345)).

Next is Phase 7 (watch history, Continue Watching, watchlists, and collections) per `docs/roadmap.md`:

1. Alembic migration for `watch_history`, `watchlists`/`watchlist_items`, and `collections`/`collection_items` (all title-level, referencing `title_id`; episodes supported in watch history per `docs/database.md`).
2. Authenticated APIs with ownership checks and pagination following existing auth/error/cursor conventions; keep public catalog pages public.
3. Frontend library surfaces (Continue Watching rail, watchlist toggle/detail, collections) with honest empty/loading/error states and no fake data, plus Vitest/Playwright coverage.
4. Deferred from Phase 6: streaming-availability filter in catalog/search API and search form once availability rows exist in a deployed environment; a live TMDB watch-provider sync run; registered partner adapters only if an authorized partner is configured. Keep rights/default-deny rules, exact TMDB attribution, and the no-fake-catalog rule.
