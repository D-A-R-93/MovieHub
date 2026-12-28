# MovieHub Technical Roadmap

This roadmap follows the phase boundaries defined for MovieHub. Phases are dependency-ordered. A phase starts only when the previous phase is implemented, tested, and documented; a phase is complete only when its automated tests pass and its critical functionality exists. No phase 2+ feature is started in the Phase 1 deliverable.

Legend: ✅ complete · 🚧 in progress · ⏳ planned

## Phase 0 — Repository inspection and technical planning ✅

Deliverables:

- Inspect the repository (confirmed empty, not a git repository; no existing work overwritten).
- Architecture document: [architecture.md](architecture.md).
- Technical roadmap: this document.
- Initial database design: [database.md](database.md).
- Folder structure, tooling versions, and architectural decisions agreed before implementation.

Exit criteria: documents and an implementation plan exist, decisions and scope limits are explicit, and Phase 1 has a testable definition of done. **Met (2026-12-27).**

## Phase 1 — Infrastructure, project structure, Docker, database, Redis, environment configuration ✅

Implemented deliverables:

- Root `docker-compose.yml` with `postgres`, `redis`, `backend`, `worker`, `scheduler`, `frontend`, `nginx`, plus `tools`-profile `migrate` and `e2e` services. Only Nginx publishes a host port (default 8080).
- Nginx single origin: `/api/` and `/health/` → FastAPI; `/` → Next.js; WebSocket upgrade support; dynamic Docker DNS resolution; baseline security headers.
- FastAPI application factory with typed settings, strict production guards, JSON structured logging, request IDs, allowed-host middleware, explicit CORS, uniform error envelope, liveness and readiness endpoints, requested-scope DB/Redis clients (no import-time connections).
- Celery worker/scheduler configured against Redis broker/result DBs with a dependency-free `system.ping` task; beat has no schedule yet.
- Alembic environment configured with no revisions (domain migrations begin Phase 2; API never runs migrations).
- Next.js 16 App Router foundation with strict TypeScript, Tailwind CSS v4, shadcn/ui configuration and a Button primitive, TanStack Query provider, Zustand/RHF/Zod installed, bilingual `/fa` (default, RTL) and `/en` (LTR) infrastructure status page, and internal `/api/health` restart probe. No product UI or fake catalog.
- PostgreSQL image with init script creating the isolated `moviehub_test` database; Redis AOF enabled; named volumes.
- `.env.example` committed, `.env` generated locally by `make dev` with mode 600 and never committed or mounted wholesale into containers.
- Make targets (`dev`, `down`, `logs`, `ps`, `migrate`, `test`, `test-e2e`, `check`, `verify`, `build-prod`), `scripts/dev.sh`, `scripts/verify.sh`, and `.github/workflows/ci.yml`.
- Automated tests: backend settings/health/error/middleware/worker unit tests and real-stack integration tests (Postgres, Redis, Celery ping); frontend Vitest tests; Playwright smoke tests through Nginx.
- README with setup, environment variables, commands, and troubleshooting.
- Production Docker image targets for backend and frontend build successfully (local production deployment/TLS is Phase 13).

Exit criteria (verified 2026-12-27):

- `make dev` bootstraps `.env` when absent, builds all images, starts the stack, and every long-running service reports healthy.
- `make verify` passes: `/health/live` 200, `/health/ready` 200 with `database` and `redis` both `ok`, `/fa` has `lang="fa"`/`dir="rtl"`, `/en` has `lang="en"`/`dir="ltr"`, root redirects to `/fa`, unknown routes return proper 404s, `/api/*` is not accidentally served by Next.js.
- Stopping PostgreSQL or Redis makes `/health/ready` return `503 not_ready` with the failing component named, without exposing details; restarting restores 200; API liveness and container health stay up during the dependency outage.
- `make check` (Ruff format/lint, mypy strict, ESLint, TypeScript), `make test` (backend unit + integration, frontend unit), and `make test-e2e` (Playwright via Nginx) pass with no failures.
- Production image targets build; `.env` is git-ignored; no real secrets are present in tracked files or images; clean start from empty named volumes succeeds.
- GitHub Actions workflow exists and has been verified remotely: the `foundation` job passed on GitHub-hosted Ubuntu (run 52249304563, 2026-12-28).

Verification record (2026-12-27, local host):

- `make dev` and `make verify`: all checks passed; all seven long-running services healthy.
- `make check`: Ruff format, Ruff lint, mypy, ESLint, and TypeScript passed.
- `make test`: backend 29 passed (27 unit + 2 real-stack integration: readiness against PostgreSQL/Redis and Celery `system.ping` round trip); frontend 12 passed.
- `make test-e2e`: Playwright 3 passed through Nginx (`root redirects to the default Persian locale`, `Persian route is RTL and reports live readiness`, `English route is LTR and can switch back to Persian`).
- `make build-prod`: `moviehub-backend:prod` and `moviehub-frontend:prod` built; both run as non-root `app` (uid 1001) and contain no `.env*` files.
- Outage/recovery: stopping PostgreSQL produced `503 {"status":"not_ready","checks":{"database":"unavailable","redis":"ok"}}`; stopping Redis produced `503` with `database:"ok"` and `redis:"unavailable"`. `/health/live` stayed `200`, the backend container ID/restart count stayed unchanged and healthy; starting each dependency restored `200 ready`.
- Clean start: `make dev` and `make verify` passed in an isolated Compose project (`COMPOSE_PROJECT_NAME=moviehub_clean`) with newly created empty named volumes, including creation of `moviehub_test`; the isolated project's containers and fresh test volumes were removed afterward. The primary project's existing volumes were preserved (deleting them was intentionally avoided), and the primary stack was restarted healthy.
- `make migrate`: Alembic environment ran successfully with no revisions.
- Secrets/dependencies: root `.env` exists with mode `600`; `.gitignore` excludes `.env`/`.env.*` except `.env.example`; `backend/uv.lock` and `frontend/pnpm-lock.yaml` are present; Docker image history shows no secret-like build arguments.
- CI: `.github/workflows/ci.yml` executed on GitHub Actions for `main`; [run 52249304563](https://github.com/D-A-R-93/MovieHub/actions/runs/52249304563) passed all steps (start stack, verify, check, tests, Playwright, production image builds, teardown). Repository: https://github.com/D-A-R-93/MovieHub.

Known accepted warnings/tooling notes: ESLint 9 emits an upstream deprecation warning (ESLint 10 currently conflicts with `eslint-config-next` plugin peers), and Starlette's `TestClient` emits a deprecation warning about using `httpx` (moving to `httpx2` needs explicit dependency approval).

## Phase 2 — Database models, migrations, authentication, user management ✅

Goal: first real Alembic revision and secure account foundation. **Completed 2026-12-28.**

Implemented deliverables:

- SQLAlchemy 2.x `Base` with deterministic naming conventions, UUID/timestamp mixins, async session factory, and model registry (`backend/app/db/`).
- Alembic revision `0001_identity_audit` creates `users`, `user_profiles`, `user_preferences`, `user_identities`, `auth_sessions`, `audit_logs` with UUID PKs, timezone-aware timestamps, check constraints, expression/partial unique indexes, FK cascade/`SET NULL` rules, and a full downgrade path. Applied to the development database; tested downgrade-to-base + upgrade-to-head on `moviehub_test`.
- Layered modules `app/modules/auth`, `app/modules/users`, and `app/modules/audit` (`router → service → repository → models`) with Pydantic request/response schemas and uniform error envelopes.
- Registration, login (username or email, case-insensitive), refresh rotation, logout, and account deletion endpoints: `GET /api/v1/auth/csrf`, `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `POST /api/v1/auth/refresh`, `POST /api/v1/auth/logout`, `GET /api/v1/users/me`, `PATCH /api/v1/users/me/profile`, `PATCH /api/v1/users/me/preferences`, `DELETE /api/v1/users/me`.
- Argon2id password hashes (timing-equalized failure path for unknown users); HS256 access JWT (15 min) + opaque refresh token (30 days) stored only as SHA-256 hash; refresh rotation marks the old session `rotated`; reuse of a revoked token revokes all active sessions for the user (`reuse_detected`) and writes `auth.refresh_reuse_detected`; expired refresh tokens are rejected without reuse revocation.
- Cookies: `mh_access` (HttpOnly, `Path=/`), `mh_refresh` (HttpOnly, `Path=/api/v1/auth`), `mh_csrf` (readable, `Path=/`); `SameSite=Lax`, `Secure` only when `APP_ENV=production`. Double-submit CSRF check (`X-CSRF-Token`) on register/login/refresh/logout and cookie-authenticated profile/preferences/delete mutations; Bearer auth skips CSRF and takes precedence; malformed Bearer headers do not fall back to cookies.
- Redis fixed-window atomic Lua rate limiting with HMAC-SHA-256 hashed keys for `register`, `login-ip`, `login-identifier`, and `refresh` scopes; `429 rate_limited` with `Retry-After`.
- Profile/preferences validation (locale, visibility, spoiler level, ISO-3166 region normalization, http/https URL validation, rejected unknown/nullable-field abuse); account deletion verifies the current password, revokes all sessions, deletes identities, anonymizes the user/profile/preferences, writes `user.account_deleted` with `sessions_revoked`, and clears cookies; old username/email can be re-registered.
- Audit trail for `auth.register`, `auth.login`, `auth.login_failed`, `auth.logout`, `auth.refresh_reuse_detected`, `user.account_deleted`, `admin.bootstrap_promoted`; IPs are stored only as HMAC-SHA-256 hashes; audit metadata/session rows contain no passwords, emails, raw tokens, or raw IPs.
- Server-side admin bootstrap CLI: `python -m app.cli promote-admin <identifier>` (active users only, idempotent, audited; no default admin credential or public endpoint). Optional auth/rate-limit settings documented in `.env.example` and passed through Compose with defaults.
- Unit tests (`tests/test_auth_security.py`, `tests/test_config.py`) and real-stack integration tests (`tests/integration/test_migrations.py`, `test_auth_api.py`, `test_users_api.py`, `test_rate_limit.py`, `test_cli_and_audit.py`).

Exit criteria verification (2026-12-28):

- Migration upgrade/downgrade reproducible on the test database: `test_migration_downgrade_to_base_and_upgrade_to_head` passes and asserts tables, named constraints, and expression/partial indexes.
- Auth/user integration tests pass against PostgreSQL `moviehub_test` and Redis logical DB 15, covering registration, duplicate conflicts, validation envelopes without password echo, login enumeration resistance, suspended-user rejection, refresh rotation/reuse, logout idempotency, expired tokens/sessions, tampering/wrong-secret/malformed tokens, CSRF missing/wrong/matching, Bearer precedence, profile/preferences validation, account deletion/anonymization/re-registration.
- Rate-limit tests verify `429` envelopes, `Retry-After`, hashed/namespaced Redis keys, TTLs, cross-IP identifier limiting, and absence of raw IPs/identifiers in keys.
- Audit/CLI tests verify hashed IPs, no secrets/identifiers in audit rows, promotion/idempotency/failure exit codes, and audit metadata.
- Quality gates: `ruff format --check`, `ruff check`, and strict `mypy app tests` pass; `make check` and `make test` pass in containers (backend unit + integration and frontend Vitest); `make verify` passes against the rebuilt stack; curl smoke through Nginx verifies register → me → profile update → refresh → logout → 401 and validation envelope; `make test-e2e` Playwright smoke passes; admin CLI smoke passes in the running backend container (`Promoted`, idempotent already-admin exit 0, unknown user exit 1).
- Dependencies added with explicit approval: `argon2-cffi`, `PyJWT`, `email-validator` (locked in `backend/uv.lock`).
- CI confirmed after pushing commit `8928e1d`: GitHub Actions [run 52260440042](https://github.com/D-A-R-93/MovieHub/actions/runs/52260440042) completed with conclusion `success` (2026-12-28).

## Phase 3 — TMDB integration and movie/TV catalog ✅

Goal: normalized catalog populated from a server-side metadata provider. **Completed 2026-12-28.**

Implemented deliverables:

- Alembic revision `0002_catalog` creates 18 catalog tables (`titles`, `movies`, `tv_shows`, `title_translations`, `genres`, `genre_translations`, `title_genres`, `people`, `person_translations`, `credits`, `seasons`, `season_translations`, `episodes`, `episode_translations`, `title_external_ids`, `title_external_ratings`, `title_videos`, `catalog_sync_runs`) plus 3 catalog-linked favorite tables (`user_favorites`, `user_favorite_genres`, `user_favorite_people`), with UUID PKs, timezone-aware timestamps, check/unique/FK constraints, partial unique index guarding one running sync per `(provider, job_type)`, and a full downgrade path. Applied to the development database via `make migrate`; tested downgrade-to-base + upgrade-to-head on `moviehub_test`.
- Normalized provider interface (`app/integrations/provider.py`: provider dataclasses, `CatalogProvider` protocol, typed provider errors) and a server-side TMDB adapter (`app/integrations/tmdb/`): stdlib `urllib.request` HTTP client with injectable opener/sleep/monotonic for tests, timeout, minimum request interval, bounded retries with exponential backoff or capped numeric `Retry-After` for 429/5xx/network errors, 404 → not-found error, sanitized 401/403/other errors and malformed-payload errors that never include the API key or provider payloads; request paths revalidated against traversal/invalid IDs; movie and TV detail/list endpoints with `append_to_response=translations,credits,videos,external_ids`; Persian season fetch merged with English with English fallback when the Persian request fails.
- Payload mapping normalizes movie/TV statuses, en/fa/original-language translations (with preferred regions `fa→IR`, `en→US`), canonical genre rows/fallbacks, cast/crew dedupe and allowed crew jobs, TV creators, official YouTube videos only, TMDB images/IMDb IDs, revenue `0 → None`, rating bounds, and season/episode translations. Sync does not invent original-language translation rows.
- Idempotent sync service (`app/modules/catalog/sync.py`, `CatalogSyncService.sync(provider, job_type)`): `full` (popular + top-rated up to `TMDB_SYNC_PAGES` pages), `incremental` (one page of popular movies/TV), and `refresh` (stored `title_external_ids` only); upsert anchored on provider external IDs with stable slugs, merge-alias resolution to canonical titles, TV seasons/episodes (fa merged when available), external rating, and recorded `catalog_sync_runs` statuses `succeeded`/`partial`/`failed` with sanitized summaries (2000-char summary / 300-char entries). Missing `TMDB_API_KEY` returns `not_configured` without creating a run or synthetic rows; a concurrent same-provider/job sync is rejected as `already_running`.
- Public catalog read API under `/api/v1` (no auth): `GET /titles`, `/titles/{identifier}`, `/titles/{identifier}/credits`, `/titles/{identifier}/external-ratings`, `/titles/{identifier}/videos`, `/movies`, `/movies/{identifier}`, `/tv-shows`, `/tv-shows/{identifier}`, `/tv-shows/{identifier}/seasons`, `/seasons/{season_id}`, `/seasons/{season_id}/episodes`, `/episodes/{episode_id}`, `/genres`, `/genres/{identifier}`, `/people`, `/people/{identifier}`, `/people/{identifier}/credits`. Identifier lookup accepts UUID or slug and follows merged aliases; soft-deleted rows and aliases are excluded from listings. Cursor pagination uses opaque base64url payloads tied to each endpoint's keyset sort (`limit` 1–100, default 20); invalid/cross-endpoint cursors return `400 invalid_cursor`. Localized fields follow requested → original language (when a translation exists) → `en` → `fa` → any available translation → source fallback, returning `localized_locale`. Successful responses set `Cache-Control: public, max-age=60`; errors use the uniform `AppError` envelope with `no-store`.
- Operator surfaces: `python -m app.cli sync-catalog [full|incremental|refresh]` (defaults to `incremental`; prints summary, prints sanitized errors to stderr, exit 0 only for `succeeded`, exit 1 for `not_configured`, `already_running`, or failed/partial); Celery task `catalog.sync_tmdb(job_type)` with allowed-job validation and its own engine/session inside the task. Beat remains empty. TMDB settings (`TMDB_API_KEY`, base/image URLs, timeout, retries, backoff, minimum interval, sync pages) validated in `app/core/config.py`, documented in `.env.example`, and passed through Compose. README and architecture/database docs updated with TMDB attribution/terms and configuration.
- Phase 3 added no new backend dependencies.

Exit criteria verification (2026-12-28):

- Catalog sync/schema integration tests (`tests/integration/test_catalog_sync.py`, 8 passing after the 2026-12-28 follow-up) run against the real test PostgreSQL with a deterministic fake provider: migration constraints/indexes, first sync create counts, duplicate sync updates without duplicate titles, merge-alias handling, seasons/episodes/ratings/videos, provider error → sanitized `partial`/`failed` runs, `already_running`/missing-key behavior, and a regression case where a new TV show reuses only existing genres/people and its `tv_shows` subtype row must be flushed before season inserts. CLI missing-key integration test (`tests/integration/test_cli_and_audit.py`) verifies exit 1, stderr names `TMDB_API_KEY`, and no rows are written.
- Catalog read API integration tests (`tests/integration/test_catalog_api.py`, 7 passing) cover localization fallback across fa/en/original/any/source for titles, people, genres, seasons, and episodes; full cursor walks and uniqueness; kind-specific routes and merged-alias/soft-delete resolution; credits/person credits ordering; external ratings and official videos; 404/`invalid_cursor`/`validation_error` envelopes with `Cache-Control: no-store`; successful responses cache for 60s.
- Unit tests cover TMDB client retries/backoff/Retry-After/min-interval/sanitized HTTP and payload errors (`tests/test_tmdb_client.py`), payload mapping and season merge edge cases (`tests/test_tmdb_mapping.py`), provider request paths/params and fallback (`tests/test_tmdb_provider.py`), settings bounds/secret handling (`tests/test_config.py`), and Celery task validation/dispatch (`tests/test_worker.py`).
- Full local verification: `make test` → backend **185 passed** (148 unit + 37 real-stack integration; 1 accepted Starlette/httpx deprecation warning), frontend Vitest **12 passed**; `make test-e2e` → Playwright **3 passed**; `make check` → `ruff format --check` (87 files), `ruff check`, strict `mypy app` (62 source files), ESLint, and `tsc --noEmit` all passed; `make verify` all checks passed; `make build-prod` built both production images; `make migrate` applied `0001_identity_audit → 0002_catalog` to the development database and `make dev` brought all seven long-running services healthy.
- Running-stack smoke through Nginx (`http://localhost:8080`): `GET /api/v1/titles?locale=fa&limit=2`, `/genres`, `/people` returned `200 {"items":[],"next_cursor":null}` with `Cache-Control: public, max-age=60` (dev DB has no synced rows and no key); bad cursor → `400 invalid_cursor`; `limit=101` → `422 validation_error`; unknown title → `404 not_found`; OpenAPI lists all 18 catalog paths; `python -m app.cli sync-catalog incremental` in the running backend exited 1 with the not-configured message and left `catalog_sync_runs`/`titles` empty.
- At Phase 3 completion, live TMDB API calls were not exercised (no real `TMDB_API_KEY` configured); provider behavior was verified with deterministic fixtures/client unit tests. Phase 3 changes were committed and pushed as `f3e18b6`; GitHub Actions [run 52280070874](https://github.com/D-A-R-93/MovieHub/actions/runs/52280070874) completed with conclusion `success` (2026-12-28). No Docker volumes were deleted.

Post-completion live-sync follow-up (2026-12-28):

- A developer-provided `TMDB_API_KEY` was configured only in the local git-ignored `.env` (mode 600) and passed to backend/worker/scheduler; it is not in the repository, docs, logs, or frontend, and CI receives no key.
- Live `sync-catalog incremental` run `191a43fb-fc92-4429-82be-4528971e30e7` finished `partial`: 40 processed, 38 created, 2 failed (`tv_show:2661`, `tv_show:13945`) with PostgreSQL `fk_seasons__title_id__tv_shows` violations. Root cause: `CatalogSyncService._sync_subtype` added a pending `TvShow` row but did not flush before season inserts when a new title reused only already-synced genres/people (so no other flush occurred), letting seasons insert before `tv_shows`.
- Fixed by flushing the newly created subtype row in `_sync_subtype` before syncing seasons; added the deterministic red→green regression test above. Retrying the two failed TV shows with a wrapper provider over the live adapter produced run `1775fc7e-c5bd-4ce1-9d33-64c2191f994e` (`succeeded`, 2 processed/2 created/0 failed). The development catalog held 40 titles, 397 seasons, 55,513 episodes, 1,407 people, 1,569 credits, and 1,097 videos.
- Live checks through Nginx: `GET /api/v1/titles?locale=en&limit=3` returned rows; `GET /api/v1/search?q=harry&locale=en` and `q=هری&locale=fa` returned Harry Potter titles; `GET /api/v1/titles/harry-potter-tv-224377?locale=fa` returned Persian overview and rating 7.9. First sync took ~16 minutes, dominated by long-running daily/long shows (e.g. 75-season programs); non-Latin original titles without a transliterated name can fall back to slugs like `title-tv-<tmdb id>`.
- `backend/tests/conftest.py` now sets `tmdb_api_key=None` in `valid_settings_kwargs` so a developer's environment key cannot leak into unit tests that assert missing-key behavior. Backend tests: **201 passed** (154 unit + 47 integration).

Known exit notes: no frontend catalog UI yet (Phase 5); search/filter API was delivered later in Phase 4; standalone person TMDB sync and episode-level credits remain future extensions; favorite tables exist but have no personalization APIs yet.

## Phase 4 — Search, filters, discovery and catalog pages ✅

Goal: users can find titles through search and filtered discovery. **Backend completed 2026-12-28 (committed as `125bcfb`); catalog/search UI pages were deferred to Phase 5 and delivered there; streaming-availability filtering remains deferred until Phase 6 creates `streaming_sources`.**

Implemented deliverables:

- Alembic revision `0003_search_indexes` enables `pg_trgm`, creates `mh_search_normalize(text)`, and adds 9 GIN indexes: `ix_titles__original_title_fts`, `ix_titles__original_title_trgm`, `ix_title_translations__title_fts`, `ix_title_translations__overview_fts`, `ix_title_translations__title_trgm`, `ix_people__original_name_fts`, `ix_people__original_name_trgm`, `ix_person_translations__name_fts`, `ix_person_translations__name_trgm`. The SQL normalizer is `IMMUTABLE STRICT PARALLEL SAFE` and applies NFKD decomposition, removes combining marks/harakat/tatweel/ZWNJ/bidi controls, folds Arabic letters to Persian forms, lowercases, and collapses whitespace. Downgrade drops the 9 indexes and function (leaving the shared `pg_trgm` extension). No new tables were added.
- Python normalization mirror (`app/modules/catalog/search.py`) follows the same rules and is verified against the SQL function on real PostgreSQL for Latin diacritics, Persian harakat, Arabic variants, ZWNJ, tatweel, and empty/whitespace inputs.
- Public search endpoints under `/api/v1`: `GET /search` (ranked title search, required `q`, optional `kind`, `genre`, `year_from`, `year_to`, `min_rating`, `language`, `sort`, `locale`, `limit`, `cursor`) and `GET /search/people` (ranked person-name search; merged aliases excluded). Ranking uses `simple` full-text search, `pg_trgm` similarity, exact normalized-title match boost, and locale weights (requested locale 1.0 vs 0.7; original title/name 0.7 or 1.0 when `original_language == locale`); overviews carry a lower title weight. Blank normalized queries return `200 {"items": [], "next_cursor": null}`. All SQL is constructed with SQLAlchemy bound parameters; user query text is never concatenated into SQL.
- Filtered browse on existing `/titles`, `/movies`, `/tv-shows`: genre (slug or UUID; unknown yields empty page), `kind` on `/titles` (fixed on `/movies`/`/tv-shows`), inclusive `year_from`/`year_to` (undated titles excluded when a bound is set), inclusive `min_rating`, case-insensitive `language`; sort allowlists (`popularity`, `rating`, `release_date`; search adds `relevance`). Invalid year ranges return a `422 validation_error` envelope with a `query.year_from` detail; other query bounds (`limit` 1–100, `q` 1–200, year 1870–2100, rating 0–10, language pattern, locale `fa|en`) are validated by FastAPI.
- Context-bound keyset cursors: every pagination cursor carries a fingerprint `f` over normalized query, locale, kind, filters, and sort; missing/mismatched/tampered/cross-endpoint cursors return `400 invalid_cursor`. Cursor stability under inserts is covered for browse and relevance ordering. Public read-only routes send `Cache-Control: public, max-age=60`; no authentication is required and non-GET methods return `405`.
- Grouped translation-match queries use PostgreSQL `MATERIALIZED` CTEs so text scoring runs once per request rather than being inlined and rescanned per outer row. The query-budget integration test issues 60 requests across 6 query shapes over 408 seeded titles and asserts p95 latency < 1.0 s; the failure investigation was resolved by the query materialization fix (not by loosening the budget).
- No backend dependencies, tables, secrets, or environment variables were added. README, architecture, database, and roadmap documentation updated.

Exit criteria verification (2026-12-28):

- Unit tests (`tests/test_catalog_search.py`, 6 passing) cover normalization, cursor fingerprints, strict date/decimal parsing, and cursor helper validation. Integration tests (`tests/integration/test_catalog_search.py`, 9 passing) cover SQL/Python normalization parity, relevance/localization/empty/injection-like queries, filters/sorts/boundaries/validation, cursor fingerprint binding, cursor stability under higher-ranked inserts, soft-deleted/merged exclusion, people search, public read-only behavior, and the p95 query budget. Migration assertions in `tests/integration/test_migrations.py` cover all 9 GIN indexes.
- Full local verification: `make check` → `ruff format --check` (91 files), `ruff check` ("All checks passed"), `mypy app` (63 source files), ESLint, and `tsc --noEmit` passed; `make test` → backend **200 passed** (154 unit + 46 real-stack integration, 1 accepted Starlette/httpx deprecation warning) and frontend Vitest **12 passed**; `make test-e2e` → Playwright **3 passed**; `make verify` all checks passed; `make build-prod` built both production images; `make migrate` applied and confirmed `0003_search_indexes` on the development database with 9 search indexes and `pg_trgm`.
- Running-stack smoke through Nginx after rebuilding backend/worker/scheduler: `GET /api/v1/search?q=test&locale=fa` → 200 `{"items":[],"next_cursor":null}` with `Cache-Control: public, max-age=60` and request/security headers; `GET /api/v1/search?q=test&year_from=2020&year_to=2010` → `422 validation_error` with `query.year_from` detail and `no-store`; `GET /api/v1/titles?sort=rating&min_rating=8&language=EN&limit=5` → 200 empty page with cache header; OpenAPI lists `/api/v1/search`, `/api/v1/search/people`, `/api/v1/titles`, `/api/v1/movies`, and `/api/v1/tv-shows`.
- Not exercised: live TMDB calls and search against synced production data (development catalog is empty; all search/budget fixtures are synthetic). Catalog/search UI pages were deferred to Phase 5 and delivered there. Phase 4 changes were committed and pushed as `125bcfb`; GitHub Actions [run 52290961615](https://github.com/D-A-R-93/MovieHub/actions/runs/52290961615) completed with conclusion `success` (2026-12-28). No Docker volumes were deleted.

Known exit notes: streaming-availability filter deferred to Phase 6; search is PostgreSQL FTS/trigram at seed scale only (no separate search engine, stemming, synonyms, keyword/mood search, or shared Redis cache); people search is name-only; standalone person TMDB sync remains a future extension. Catalog/search UI pages arrived in Phase 5.

## Phase 5 — Frontend design system and responsive interfaces ✅

Goal: replace the temporary Phase 1 status shell with the real cinematic bilingual product experience. **Completed 2026-12-28.**

Implemented deliverables:

- Design tokens and dark cinematic design system in `frontend/src/app/globals.css` (surface/ink/accent palette, Persian-capable typography stack, spacing, radii, elevation, focus ring, motion with `prefers-reduced-motion` support) plus shadcn-style UI primitives in `src/components/ui/`: `Button`, `Card`, `Badge`, `Alert`, `Input`, `Select`, `Skeleton`, and `EmptyState`. Shared loading skeleton, empty, error/retry, and not-found patterns are used across pages.
- Bilingual shell: `src/app/[locale]/layout.tsx` sets `<html lang dir>` and message catalogs; `SiteHeader` provides skip link, primary navigation with `aria-current`, quick search, and a locale switch that preserves the current path and query; `SiteFooter` renders the exact TMDB attribution on every page in both locales. Layout uses logical properties (RTL/LTR mirrored), visible focus states, labeled controls, single `h1` per page, and semantic landmarks.
- Typed API layer: `src/lib/api/client.ts` (relative `/api/v1` URLs, request timeout/abort, envelope-aware `ApiError`, `no-store`), `src/lib/api/schemas.ts` (Zod schemas mirroring the Phase 3/4 contracts), `src/lib/api/errors.ts` (failure classification and retry policy: only network/5xx retry), and `src/lib/api/hooks.ts` (TanStack Query keys including locale/filters, infinite queries for cursor pagination). URL state, validation, and describe/serialize logic live in `src/lib/search-params.ts`; route/path helpers in `src/lib/routes.ts`; formatting in `src/lib/format.ts`; allowlists in `src/lib/url.ts`.
- Localized product routes under `src/app/[locale]/`:
  - `/fa`, `/en` — home hero with quick search form, primary CTAs, popular/trending movie and TV rails with horizontal scroll cards, loading skeletons, per-rail error/retry, and an honest `catalog-empty` state when the catalog is empty.
  - `/search` — tabs/radio scope Titles vs People; browse/title-search form with query, kind, genre, year-from/to, minimum rating, original language, and sort allowlist; people mode searches names only and hides title filters; URL-synced state; inline validation messages for year range, language code, and rating; invalid URL filters show an alert and suppress fetching; Reset all; cursor "Load more" with next-page errors and retry; empty states distinguish "no titles match criteria" from "no query" and "no people found".
  - `/titles/[identifier]` — loading, not-found, and error/retry states; movie and TV detail; overview/tagline, genres, released/runtime/status metadata; rating and vote count; cast/crew split with links to person pages; external ratings with allowlisted source links (unsafe links suppressed); official YouTube video references as external links only (`noopener noreferrer`); TV seasons as accessible accordion buttons (`aria-expanded`/`aria-controls`) that lazy-load episodes on first open; honest playback-unavailable panel stating no authorized provider is configured and that MovieHub does not scrape, host, proxy, or bypass DRM.
  - `/people/[identifier]` — biography, details, and cursor-paginated credits with roles, title links, and localized kind labels; no-biography/no-credits fallbacks; not-found and error/retry.
  - `/status` — hosts the readiness panel (ready/degraded/unreachable/invalid payload/retry); the Phase 1 readiness shell is folded into this diagnostics route while `/fa` and `/en` are now product home pages.
- Right-aware frontend: `MediaImage` renders TMDB-host images only and falls back to a styled placeholder for untrusted paths; `safeExternalUrl` accepts only http/https; YouTube video URLs are constructed from the video key. No provider keys or secrets exist in frontend code; the frontend never calls TMDB.
- The Phase 5 frontend work added no backend changes, migrations, dependencies, environment variables, or secrets. `scripts/verify.sh` was extended to assert TMDB attribution on `/fa` and `/en`, 200 responses for the new routes, and `lang`/`dir` on search pages, plus 404 for unknown nested locale routes. (A subsequent live-sync follow-up fixed a Phase 3 backend sync bug and test fixture isolation; see Phase 3 follow-up and Phase 5 verification below.)
- Tests: Vitest unit tests (`format`, `search-params`, `client`, `url`, `errors`, `routes`, `i18n/config`, `readiness-panel`) and component tests (`site-header`, `title-card`, `home-experience`, `search-experience`, `title-detail-view`, `person-detail-view`) with a jsdom setup that mocks `next/image` and registers RTL cleanup. Playwright specs `e2e/foundation.spec.ts`, `e2e/search.spec.ts`, and `e2e/catalog.spec.ts` cover real-backend flows (state-agnostic for an empty or populated catalog via `e2e/helpers.ts`) and route-mocked populated fixtures.

Exit criteria verification (2026-12-28):

- Frontend unit/component tests: **14 files, 94 tests passed** (`pnpm test` on host and in the `make test` tool container). Backend tests: **201 passed** (154 unit + 47 real-stack integration after the live-sync regression test; 1 accepted Starlette/httpx deprecation warning) — originally 200 at Phase 5 completion before the follow-up.
- E2E: `make test-e2e` → **21 passed** through Nginx on the empty catalog (19.2s) and rerun **21 passed** (19.4s) after live TMDB sync populated the development catalog. Real-backend specs adapt via `e2e/helpers.ts` (`waitForCatalogSettled`, `waitForSearchSettled`, `waitForPeopleSettled`): if only the honest empty-state test id is present they assert its copy and zero cards; if cards are present they assert visible cards and no empty-state notice. They cover redirect, shell/RTL/LTR, skip link/landmarks, TMDB attribution, home catalog honesty, quick search, live status diagnostics, labeled search controls, invalid form/URL validation, Reset all, people scope, scope switching, locale switch preserving path+query, responsive no-overflow at 1280×800 and 390×844, and unknown title/person 404 states. Route-mocked fixture specs cover populated home rails, movie detail (official video filtering, unsafe link suppression, playback honesty), TV seasons lazy episodes, person detail, search cursor pagination, and people cards.
- Quality gates: `make check` clean (Ruff format/lint, mypy, ESLint, `tsc --noEmit`); `pnpm lint` and `pnpm typecheck` clean on host; `pnpm build` succeeded on Next 16.5.3 (Turbopack) with `/[locale]` routes generated; `make verify` passed all checks including 7 healthy services, new-route 200s, attribution, and locale attributes; `make build-prod` built both production targets. Frontend container rebuilt and healthy.
- Accessibility verification is structural and responsive (labels, landmarks, single `h1`, skip link, `aria-current`, `aria-expanded`, focus-visible styles, keyboard-accessible controls, no horizontal overflow at desktop/mobile). No automated axe-core/Lighthouse audit dependency was added; adding one requires an explicit dependency decision and remains open for Phase 13 hardening.
- Populated real-catalog rendering was subsequently exercised against live TMDB sync on 2026-12-28 (see Phase 3 follow-up): the live API and Phase 5 pages serve the 40 synced titles, and the E2E suite passes in the populated state. Deterministic route-mocked fixtures remain the stable CI verification path since CI has no TMDB key. Playback provider integration is intentionally absent until Phase 6. Phase 5 changes plus the live-sync bug fix, fixture isolation, and E2E catalog-state updates were verified locally (`make check`, `make test`, `make test-e2e`, `make build-prod`) and committed/pushed as `1c79fad`; its CI [run 52304677891](https://github.com/D-A-R-93/MovieHub/actions/runs/52304677891) failed in Playwright on a fresh, unmigrated CI database (fixed in commit `fc84db4`; see Phase 6 verification). Phase 4 commit `125bcfb` passed GitHub Actions [run 52290961615](https://github.com/D-A-R-93/MovieHub/actions/runs/52290961615). No Docker volumes were deleted.

Known exit notes: no auth/account UI yet (Phase 2 API only); no streaming availability/player (Phase 6) — the title page shows an honest unavailable panel and the availability filter is absent until `streaming_sources` exists; no user library/personalization UI (Phases 7–8); real-backend E2E works with either an empty or a populated catalog, while populated-state assertions also rely on route-mocked fixtures for deterministic CI; no axe-core/Lighthouse dependency; local dev catalog is populated from live TMDB sync (no seed/fake rows in the repo); Phase 5 changes and the live-sync follow-up were committed/pushed as `1c79fad`.

## Phase 6 — Streaming architecture and player integration ✅

Goal: show legal availability and support authorized playback paths. **Completed 2026-12-28.**

Implemented deliverables:

- **Schema (`0004_streaming`):** creates `streaming_providers`, `streaming_sources`, and `subtitles` in `backend/app/modules/streaming/models.py` with full downgrade, named constraints, `CHECK`s on integration type/offer/quality/region/window/formats/sources, partial availability indexes, and `UNIQUE NULLS NOT DISTINCT` natural keys. Provider credentials are never stored in the database.
- **Provider policy (`app/integrations/streaming/`, `app/modules/streaming/policy.py`):** server-side partner adapter protocol and registry with **no partner adapters shipped**; a provider plays/embeds/watch-parties only when its policy resolves to permitted. `deep_link` providers play only as external links to a validated HTTPS deep link on an allowlisted host (default `www.themoviedb.org`); `manual` behaves the same with the manual integration mode; `partner_api` requires a registered, configured adapter; unknown integration types fail closed. `watch_party_allowed` requires both the database flag and the provider slug in the server-side `STREAMING_WATCH_PARTY_ALLOWED_SLUGS` allowlist (default empty). Partner playback sessions are minted server-side through the adapter protocol (`create_session`) only after policy checks; no session tokens are cached or exposed to the frontend.
- **Availability ingestion (`app/modules/streaming/sync.py`):** `run_availability_sync` / `python -m app.cli sync-availability [--regions us,ir]` / Celery task `streaming.sync_availability` ingest region/offer/quality/deep-link availability from the configured metadata provider (TMDB watch providers) for synced titles. Per-title transactions, stale-source deactivation, idempotent upserts by natural key, policy-flag preservation, inactive/non-`deep_link` provider skipping, and rejection of invalid/evil deep links (recorded in sanitized error summary, status `partial`). Missing `TMDB_API_KEY` returns `not_configured` with nothing stored.
- **Deep-link and subtitle URL validation (`app/modules/streaming/links.py`):** strict HTTPS-only allowlisted-host validation rejects credentials, fragments, non-443 ports, control characters, oversized URLs, missing paths, and non-strings, preventing open redirects; subtitle hosts are allowlisted separately via `STREAMING_ALLOWED_SUBTITLE_HOSTS` (default empty = default deny).
- **Public APIs (`GET /api/v1/titles/{identifier}/availability`, `GET /api/v1/titles/{identifier}/subtitles`):** region/offer/quality/season/episode filtering (default region `STREAMING_REGIONS`, default `US`), active in-window sources only, playable policy only, ordered results, `Cache-Control: public, max-age=60`. Subtitle responses expose metadata only for `provider`/`licensed` rows on allowlisted hosts (no `source_url`), defaulting to an empty list until an authorized host is configured.
- **Service invariants (`StreamingService`):** provider/source/subtitle write helpers enforce slug/name/type/URL/region/window/target-ownership rules, require active providers, reject partner sources without a registered configured adapter, require uploader + clean HTTPS URL for user subtitles, and require allowlisted hosts for licensed/provider subtitles.
- **Frontend:** title-detail sidebar now renders `TitleAvailabilitySection` via `useTitleAvailability`: loading, error with retry, honest `playback-unavailable` state when no permitted offers exist, localized offer/quality/watch-party badges, provider logo via allowlisted `MediaImage`, and `Watch on {provider}` external links rendered only for `playback.playable` offers with a clean HTTPS URL (`safeHttpsUrl`, `target="_blank" rel="noopener noreferrer"`). Disclaimers state that MovieHub does not host/stream video. New `title.*` availability messages exist in `fa.json`/`en.json`; exact TMDB attribution remains in the shared footer.
- **Configuration:** `STREAMING_REGIONS`, `STREAMING_ALLOWED_DEEP_LINK_HOSTS`, `STREAMING_ALLOWED_SUBTITLE_HOSTS`, and `STREAMING_WATCH_PARTY_ALLOWED_SLUGS` are documented in `.env.example` and passed by Compose. No new dependencies were added; no provider credentials exist in frontend code.

Exit criteria verification (2026-12-28):

- Backend tests: **271 passed** (206 unit + 65 real-stack integration; 1 accepted Starlette/httpx deprecation warning). Phase 6 integration tests: `tests/integration/test_streaming_sync.py` (9 tests: idempotent sync, stale deactivation, policy-flag preservation, invalid deep-link rejection, inactive/non-deep-link provider skipping, per-title failure isolation, region override, missing-key CLI/not-configured); `tests/integration/test_streaming_api.py` (9 tests: region/offer/quality/window filtering, query validation envelopes, TV season/episode targets, rights policy + watch-party allowlist + default-deny partner API, partner adapter session/policy with a fixture adapter, subtitle row-level licensing and host allowlist, service invariants and idempotent upserts, database CHECK/unique constraints, cascade/restrict FKs); `tests/integration/test_migrations.py` updated for `0004_streaming` tables, constraints, and indexes. Fixture adapters/providers only; no live partner API calls.
- Frontend tests: **14 files, 97 tests passed**; `title-detail-view` covers permitted offers, unsafe-link and non-playable suppression, watch-party badge, empty/unavailable state, loading, and error/retry. Playwright: **21 passed**; the mocked movie-detail spec renders a permitted fixture provider with safe link attributes and suppresses an unsafe `javascript:` link and a non-playable `partner_api` provider; the TV spec asserts the honest unavailable state when availability is empty.
- Quality gates: `make check` clean (`ruff format --check` 107 files, `ruff check`, `mypy app` 74 source files, ESLint, `tsc --noEmit`); `make test` green; `make verify` all checks passed with all 7 services healthy; `make build-prod` built both production targets; development database at `0004_streaming (head)` via `alembic upgrade head`.
- Not exercised: no real third-party streaming partner exists or is configured, so partner session minting and embed paths are tested only through registered fixture adapters; availability ingestion was exercised with deterministic fake availability providers, not a live TMDB watch-providers run (the local dev key is not used by automated tests). No Docker volumes were deleted. Phase 5 was committed/pushed as `1c79fad`; Phase 6 was committed/pushed as `2923217`, and both CI runs failed in Playwright because fresh CI volumes had no migrated dev database. Fix commit `fc84db4` added a `make migrate` CI step and a catalog API check in `scripts/verify.sh`; CI [run 52317085345](https://github.com/D-A-R-93/MovieHub/actions/runs/52317085345) passed (reproduced locally in an isolated fresh-volume stack: unmigrated API 500s and 12 E2E failures, then after migrate 21 E2E passing).

Known exit notes: no streaming-availability filter in the Phase 4 search API/search form yet (deferred follow-up); no embedded player UI (no permitted embeddable partner is configured); no Watch Party implementation yet (Phase 9 will consume the policy flags); no subtitle download/upload API or UI (metadata read only, default-deny); live metadata sync is still manual/on-demand.

## Phase 7 — Watch history, Continue Watching and watchlists ⏳

Goal: personal library primitives.

Deliverables:

- Migration for `watch_history`, `watchlists`, `watchlist_items`, `collections`, `collection_items` (title-level `user_favorites` and favorite genre/person links were already created in revision `0002_catalog`; add APIs for them here), with episode-aware history and title-level lists.
- Progress endpoints (upsert per user/title/episode, cap progress, completion rule), Continue Watching endpoint ordered by recent incomplete activity, history privacy controls/clear.
- Watchlist/collection CRUD, default watchlist, privacy (private/unlisted/public), share links, ordering, pagination; ownership authorization tests.
- UI: continue-watching rail, add-to-watchlist, collection management, empty/loading states; localized labels.

Exit criteria: integration tests cover upsert idempotency, concurrent progress updates, completion semantics, private list access denial, cursor pagination; no cross-user data leakage in any list endpoint; Playwright smoke coverage for library flows.

## Phase 8 — Personalized recommendations and Mood-based Cinema ⏳

Goal: transparent recommendations and mood discovery.

Deliverables:

- Migration for keywords/moods and recommendation caches (`keywords`, translations, `title_keywords`, `moods`, `mood_translations`, `title_moods`, `user_recommendations` or snapshot tables, `similar_titles`), plus interaction signals derived from ratings, favorites, history, lists.
- Deterministic scoring engine with algorithm version, explanations, filters for already-watched/excluded content, diversity guardrails, cache expiration and invalidation on preference/rating changes.
- Mood catalog seeded with the ten target moods and metadata mapping; natural-language mood endpoint via a modular parser/adapter (optional LLM adapter only if configured; baseline works without external keys) returning ranked titles with explanations.
- Personalized home feed endpoint and UI section; "why this recommendation" display.

Exit criteria: unit tests for scoring determinism, explanation presence, exclusions, and cache invalidation; integration tests for personalized feed authorization; mood endpoint handles vague/unmatched input gracefully; no recommendation call is required from the client to render baseline pages.

## Phase 9 — Watch Party and real-time communication ⏳

Goal: synchronized shared viewing for content whose provider permits it.

Deliverables:

- Migration for `watch_parties`, `watch_party_members`, `watch_party_messages`.
- WebSocket endpoint behind Nginx with authenticated session, room authorization, host controls, play/pause/seek/position sync, host transfer, member list, presence, chat, reactions, room expiry, reconnect snapshot/subscribe flow using Redis ephemeral state/pub-sub and PostgreSQL durable room/messages.
- Server-side gate: room creation/source change allowed only when provider policy permits watch parties; no video redistribution/proxying.
- Rate limiting, message validation, member capacity, invite/share links (unguessable room codes), abuse reporting hooks.
- UI room flow with graceful reconnection and degraded states.

Exit criteria: protocol tests for revision ordering, drift correction, reconnect and host transfer; authorization tests reject non-members and forbidden providers; multi-client integration test using two sessions shows synchronized state transitions; expiry and cleanup tested; load test documents baseline limits.

## Phase 10 — Social features and release calendar ⏳

Goal: community feedback, follows, notifications, and release awareness.

Deliverables:

- Migration for `reviews`, `review_comments`, `ratings`, `reports`, `moderation_actions`, `user_follows`, `subscriptions`, `notification_preferences`, `notifications`, and any `user_activity` refinements. Ratings/reviews remain title-level in this phase; episode-level ratings/reviews require an explicit later migration and API change.
- Review CRUD with spoiler flag, one active review per user/title, comment threading limits, ratings upsert, reporting and moderator resolution workflows; rate limiting and pagination.
- Title follow (`subscriptions`) for new-season/episode/streaming-change alerts, notification preferences per channel/event, deduplicated in-app notifications; outbound email/Telegram delivery adapters behind config (not required to be configured for in-app behavior).
- Release calendar endpoints and UI using catalog air/release dates with region-aware availability when available; ICS feed (optional) generated server-side.
- Social UI: ratings, reviews, comments, follows, calendar, notification center; Telegram Mini App deep links later.

Exit criteria: spoiler-safe serialization tests; moderation/report permission and audit tests; notification deduplication and preference suppression tests; calendar timezone boundary tests; abuse/rate limit tests; no private watch activity leaks publicly without explicit setting.

## Phase 11 — Admin panel ⏳

Goal: safe operational control surface.

Deliverables:

- Admin-only routes/UI (role checks server-side and reflected in navigation) for catalog review/merge, sync run monitoring/triggering, user moderation (suspend/reinstate with audit), report queue, review/comment moderation, provider/source configuration views (never showing secrets), notifications/test deliveries, featured collections.
- Audit trail coverage for every mutating admin action; optimistic concurrency on moderation decisions; no destructive actions without confirmation.
- Admin API tests for RBAC, authorization boundaries, audit writes; admin Playwright smoke tests with seeded admin account in test environment only.

Exit criteria: every admin mutation writes `audit_logs` and is tested for non-admin denial; secrets never appear in admin responses/logs; moderation queues paginate and handle concurrent actions; admin UI accessible in both locales.

## Phase 12 — Telegram Bot and Mini App integration ⏳

Goal: first-class Telegram experience on the same backend.

Deliverables:

- Bot webhook endpoint validating Telegram secret token; command handlers for search, title lookup, watchlist/notifications opt-in where appropriate; linking Telegram identity to existing account; server-side `initData` validation with freshness/replay protection; no client-trusted user fields.
- Mini App entry uses the same Nginx origin and frontend routes; Telegram theme/viewport integration without breaking RTL; login exchange for session cookie; deep links to titles and shared watchlists; invite links for watch parties.
- Notification delivery through Telegram adapter with per-user preferences, rate limits, retry/backoff, and opt-out handling; server-only `TELEGRAM_BOT_TOKEN`; missing token disables integration cleanly with documented setup.
- Privacy policy disclosure for Telegram data; tests use fixture initData signed with test secret, never real bot tokens.

Exit criteria: signed/unsigned/expired/tampered `initData` tests; webhook secret rejection tests; identity linking prevents account takeover; Mini App E2E smoke runs through Nginx with test auth; bot delivery retries idempotently; no secrets in frontend bundle or logs.

## Phase 13 — Testing, optimization, security audit and deployment ⏳

Goal: production readiness and hardening.

Deliverables:

- Comprehensive test suites (unit, integration, contract, E2E, load/performance baseline, accessibility audits) and coverage targets for critical modules.
- Security audit: dependency and container scanning, auth/session/CSRF/CORS/Host checks, injection/XSS/SSRF review, rate-limit coverage, secret scanning, headers/CSP, file upload safety, privacy/data-retention review, provider rights-policy verification.
- Performance: query/index review with `EXPLAIN`, cache hit-rate tuning, bundle splitting and image optimization, pagination limits, timeouts and backpressure, worker concurrency tuning.
- Production deployment artifacts: multi-stage production images (already targeted in Phase 1), production Compose or orchestrator manifests with TLS termination, HSTS, secure secrets injection, backups/restore runbook, migration/rollout procedure, observability/alerting, log retention.
- CI/CD: full pipeline including E2E, security scans, image publishing/versioning, deployment gates; documented rollback.
- Operational runbooks and updated documentation; remove temporary Phase 1 diagnostics from product routes.

Exit criteria: all quality gates green in CI; security audit findings fixed or explicitly accepted; backup/restore rehearsed; production-like deployment smoke tests pass including TLS; no known critical/high vulnerabilities; runbooks verified; release checklist signed off.

## Immediate next steps after Phase 6

1. Start Phase 7 (watch history, Continue Watching, watchlists/collections): migration for `watch_history`, `watchlists`, `watchlist_items`, `collections`, `collection_items`; progress endpoints; ownership/authorization tests; Continue Watching and watchlist UI.
2. Add the streaming-availability filter to the Phase 4 catalog/search API and the Phase 5 search form now that `streaming_sources` exists (deliberately deferred out of Phase 6); keep availability default-denied.
3. ✅ Done 2026-12-28: a developer-provided `TMDB_API_KEY` was configured server-side only (local git-ignored `.env`), live incremental sync was run (fixing the TV subtype-flush bug found on 2 of 40 titles), and live search/detail/E2E were verified against the 40 synced titles including Persian queries. Remaining hardening: batch/cap season+episode ingestion for long-running shows, schedule incremental syncs only in later ops phases, and keep the key out of CI (automated tests remain fixture-based).
4. Consider an automated accessibility audit (axe-core/Lighthouse) in Phase 13, or earlier with explicit dependency approval; current verification is structural/responsive assertions only.
5. Revisit the Starlette `TestClient` `httpx` deprecation warning when new test dependencies are approved (`httpx2` requires explicit dependency approval and was previously declined).
6. Consider ESLint 10 once `eslint-config-next`'s plugin peers support it; currently pinned to ESLint 9.39.5 which emits an upstream deprecation warning. Revisit during Phase 13 tooling refresh if not earlier.
7. Consider a measured search/catalog cache layer and `EXPLAIN` review on a larger corpus during Phase 8/13 if query volume or latency justifies it; currently only HTTP `Cache-Control` headers are used.
8. Phase 5 (`1c79fad`) and Phase 6 (`2923217`) are committed and pushed. CI runs 52304677891 and 52313372948 failed on an unmigrated fresh CI database; commit `fc84db4` runs `make migrate` in CI and asserts the catalog API in `scripts/verify.sh`, and [run 52317085345](https://github.com/D-A-R-93/MovieHub/actions/runs/52317085345) passed. The TMDB key is only in local `.env` and is not part of the commit. Earlier confirmed CI: Phase 4 commit `125bcfb` [run 52290961615](https://github.com/D-A-R-93/MovieHub/actions/runs/52290961615), Phase 3 commit `f3e18b6` [run 52280070874](https://github.com/D-A-R-93/MovieHub/actions/runs/52280070874), Phase 2 commit `8928e1d` [run 52260440042](https://github.com/D-A-R-93/MovieHub/actions/runs/52260440042), and Phase 1 [run 52249304563](https://github.com/D-A-R-93/MovieHub/actions/runs/52249304563) all completed with conclusion `success`.
