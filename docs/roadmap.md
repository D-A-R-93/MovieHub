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

## Phase 3 — TMDB integration and movie/TV catalog ⏳

Goal: normalized catalog populated from a server-side metadata provider.

Starting point: Phase 2 is complete; the identity/audit tables and layered module pattern are in place. Phase 3 adds a new Alembic revision for catalog tables and integrates TMDB server-side only (documenting required `TMDB_API_KEY`, with an injectable/fake adapter for tests when the key is absent); do not begin Phase 4 search until Phase 3 tests pass.

Deliverables:

- Migration for catalog tables: `titles`, `movies`, `tv_shows`, translations, `genres`, `title_genres`, `people`, `person_translations`, `credits`, `seasons`, `episodes`, translation tables, `title_external_ids`, `title_external_ratings`, `title_videos`, `catalog_sync_runs`, plus `user_favorites`/favorite genre/person links.
- TMDB adapter behind an interface; credentials read only from server env/config; timeouts, retries, rate limiting, mapping to provider IDs. If `TMDB_API_KEY` is missing, the adapter interface and configuration docs exist and catalog sync reports a clear "not configured" state instead of faking data.
- Idempotent Celery sync tasks (full/refresh/incremental) with progress and sanitized error logging; dedupe via provider external IDs and merge pointer; localization ingest for Persian and English.
- Catalog read endpoints in `/api/v1` for titles, movies, TV shows, seasons, episodes, genres, people, credits, and external ratings with cursor pagination and translation fallback.
- TMDB attribution and terms compliance; only metadata, links, and official video references are stored; no unauthorized media rehosting.

Exit criteria: catalog sync tests run with deterministic adapter fixtures and against the test DB; duplicate sync does not create duplicate titles; Persian/English fallback order tested; missing-key behavior tested; API contract tests pass.

## Phase 4 — Search, filters, discovery and catalog pages ⏳

Goal: users can find titles through search and filtered discovery.

Deliverables:

- PostgreSQL full-text/trigram indexes in a dedicated migration; search endpoint with ranking, localization, diacritic/Arabic character normalization, pagination cursors.
- Filter endpoints: genre, type, year range, rating, original language, streaming availability (when Phase 6 exists), sort options with allowlists.
- Search/discovery service tests including query sanitization, empty results, locale fallback, and performance budgets on seed fixtures.
- Catalog UI pages (title detail, person detail, browse/search results) after Phase 5 design system conventions are in place; if delivered before Phase 5, they use only foundation primitives and are restyled in Phase 5.

Exit criteria: search relevance basic test cases, filter combinations, cursor stability under inserts, and endpoint authorization all pass; p95 query budget tested at seed scale; no raw SQL built from user strings.

## Phase 5 — Frontend design system and responsive interfaces ⏳

Goal: replace the temporary Phase 1 status shell with the real cinematic bilingual product experience.

Deliverables:

- Design tokens (dark cinematic palette, typography with Persian-capable font stack, spacing, radii, elevation, motion with reduced-motion support), shadcn/ui component set, loading/empty/error/skeleton patterns.
- Persian-first RTL layout audit and English LTR parity across all components; logical CSS properties only; accessible focus states, labels, keyboard navigation, contrast.
- Global navigation, search entry, title cards/rails, detail pages, player/embed surfaces (only for authorized provider playback), responsive desktop/tablet/mobile layouts.
- Component tests and visual smoke coverage; Phase 1 readiness page is removed or folded into a proper diagnostics route once product pages exist.

Exit criteria: core pages render at mobile/desktop viewports in both locales with correct `lang`/`dir`; Lighthouse-style accessibility checks (labels, landmarks, contrast) pass for core flows; no untranslated hard-coded user-facing strings; no fake catalog data presented as real.

## Phase 6 — Streaming architecture and player integration ⏳

Goal: show legal availability and support authorized playback paths.

Deliverables:

- Migration for `streaming_providers`, `streaming_sources`, `subtitles`; provider registry/config server-side; rights flags including watch-party permission and default deny.
- Availability ingestion from configured metadata providers with region/offer/quality and deep links; "where to watch" endpoints and UI.
- Provider adapters define whether playback is deep-link only, embeddable, or partner API; no scraping, no DRM circumvention, no proxying protected streams. Missing credentials result in disabled integration with documented config.
- Subtitle metadata endpoints; only authorized sources. Playback sessions/tokens if required by a partner are minted server-side and never cached inappropriately.
- Authorization tests proving disallowed providers cannot be played/embedded; link validation prevents open redirects.

Exit criteria: availability tests per region/offer; rights-policy tests for disallowed playback and watch party; deep links validated; subtitle licensing paths enforced; UI/player integration tests only against permitted fixture providers.

## Phase 7 — Watch history, Continue Watching and watchlists ⏳

Goal: personal library primitives.

Deliverables:

- Migration for `watch_history`, `watchlists`, `watchlist_items`, `collections`, `collection_items`, `user_favorites` (if not already created), with episode-aware history and title-level lists.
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

## Immediate next steps after Phase 2

1. Phase 3 starts with the catalog Alembic revision and TMDB integration interface/adapters; read [architecture.md](architecture.md) and [database.md](database.md) for the catalog contract. Do not begin catalog/provider work until the Phase 2 state is accepted.
2. Keep the TMDB API key server-side and document it (`.env.example` commented placeholder); if the key is absent, implement the integration interface and a fake adapter for tests rather than failing silently.
3. Revisit the Starlette `TestClient` `httpx` deprecation warning when new test dependencies are approved (`httpx2` requires explicit dependency approval and was previously declined).
4. Consider ESLint 10 once `eslint-config-next`'s plugin peers support it; currently pinned to ESLint 9.39.5 which emits an upstream deprecation warning. Revisit during Phase 13 tooling refresh if not earlier.
5. CI for the Phase 2 commit should be confirmed on GitHub Actions after pushing (`main`); the Phase 1 baseline run was 52249304563.
