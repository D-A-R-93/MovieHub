from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

import structlog
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.time import utcnow
from app.integrations.provider import (
    CatalogProvider,
    ListName,
    MediaType,
    ProviderCredit,
    ProviderEpisode,
    ProviderError,
    ProviderPayloadError,
    ProviderSeason,
    ProviderTextTranslation,
    ProviderTitle,
    ProviderTitleRef,
    ProviderTitleTranslation,
    ProviderVideo,
)
from app.integrations.tmdb.provider import create_tmdb_provider
from app.modules.catalog.genres import resolve_tmdb_genre
from app.modules.catalog.models import (
    CatalogSyncRun,
    Credit,
    Episode,
    EpisodeTranslation,
    Genre,
    GenreTranslation,
    Movie,
    Person,
    Season,
    SeasonTranslation,
    Title,
    TitleExternalId,
    TitleExternalRating,
    TitleGenre,
    TitleTranslation,
    TitleVideo,
    TvShow,
)
from app.modules.catalog.slugs import person_slug, title_slug

logger = structlog.get_logger(__name__)

JobType = Literal["full", "incremental", "refresh"]

_JOB_TYPES = frozenset({"full", "incremental", "refresh"})
_MEDIA_TYPES: tuple[MediaType, ...] = ("movie", "tv_show")
_FULL_LISTS: tuple[ListName, ...] = ("popular", "top_rated")
_INCREMENTAL_LISTS: tuple[ListName, ...] = ("popular",)
_NUMERIC_ID = re.compile(r"^[0-9]+$")
_YOUTUBE_KEY = re.compile(r"^[A-Za-z0-9_-]{6,64}$")
_ALLOWED_VIDEO_TYPES = frozenset({"trailer", "teaser", "clip", "featurette", "other"})
_MAX_ERROR_SUMMARY_LENGTH = 2000
_MAX_ERROR_ENTRY_LENGTH = 300
_MAX_CREDIT_ORDER = 32767


class SyncAlreadyRunningError(Exception):
    """Raised when a provider/job-type sync is already running."""


@dataclass
class _Counters:
    processed: int = 0
    created: int = 0
    updated: int = 0
    skipped: int = 0
    failed: int = 0
    cursor: str | None = None


def _as_media_type(value: str) -> MediaType | None:
    if value == "movie":
        return "movie"
    if value == "tv_show":
        return "tv_show"
    return None


def _valid_ref(ref: ProviderTitleRef) -> bool:
    return ref.media_type in {"movie", "tv_show"} and bool(_NUMERIC_ID.fullmatch(ref.external_id))


def _tmdb_source_url(media_type: MediaType, external_id: str) -> str:
    segment = "movie" if media_type == "movie" else "tv"
    return f"https://www.themoviedb.org/{segment}/{external_id}"


def _imdb_source_url(imdb_id: str) -> str:
    return f"https://www.imdb.com/title/{imdb_id}/"


def _safe_smallint(value: int | None) -> int | None:
    if value is None:
        return None
    return max(0, min(value, _MAX_CREDIT_ORDER))


def _format_item_error(ref: ProviderTitleRef, exc: BaseException) -> str:
    if isinstance(exc, ProviderError):
        detail = f"{exc.code}: {exc.message}"
    elif isinstance(exc, IntegrityError):
        detail = "database constraint error"
    else:
        detail = f"unexpected {type(exc).__name__}"
    return f"{ref.media_type}:{ref.external_id} {detail}"[:_MAX_ERROR_ENTRY_LENGTH]


def _format_source_error(
    media_type: MediaType,
    list_name: ListName,
    page: int,
    exc: BaseException,
) -> str:
    if isinstance(exc, ProviderError):
        detail = f"{exc.code}: {exc.message}"
    else:
        detail = f"unexpected {type(exc).__name__}"
    return f"list {media_type}/{list_name} page {page} {detail}"[:_MAX_ERROR_ENTRY_LENGTH]


class CatalogSyncService:
    """Idempotent catalog ingestion on top of a server-side metadata provider."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings

    async def sync(
        self,
        provider: CatalogProvider,
        job_type: JobType,
        *,
        triggered_by_user_id: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        if job_type not in _JOB_TYPES:
            raise ValueError(f"Unsupported catalog sync job type: {job_type}")
        base: dict[str, Any] = {"provider": provider.name, "job_type": job_type}
        if not provider.is_configured():
            return {
                **base,
                "status": "not_configured",
                "run_id": None,
                "message": (
                    "Catalog provider is not configured. Set TMDB_API_KEY in the server "
                    "environment to enable catalog sync."
                ),
            }

        try:
            run_id = await self._create_run(
                provider_name=provider.name,
                job_type=job_type,
                triggered_by_user_id=triggered_by_user_id,
            )
        except SyncAlreadyRunningError:
            return {
                **base,
                "status": "already_running",
                "run_id": None,
                "message": "A catalog sync with this provider and job type is already running.",
            }

        logger.info(
            "catalog_sync_started",
            provider=provider.name,
            job_type=job_type,
            run_id=str(run_id),
        )
        counters = _Counters()
        errors: list[str] = []
        source_failed = False

        try:
            if job_type == "refresh":
                refs = await self._load_refresh_refs(provider.name)
            else:
                refs, list_errors, source_failed = self._collect_refs(provider, job_type)
                errors.extend(list_errors)

            seen: set[tuple[str, str]] = set()
            for ref in refs:
                dedupe_key = (ref.media_type, ref.external_id)
                if dedupe_key in seen:
                    counters.skipped += 1
                    continue
                seen.add(dedupe_key)
                counters.processed += 1
                counters.cursor = f"{ref.media_type}:{ref.external_id}"
                if not _valid_ref(ref):
                    counters.skipped += 1
                    errors.append(f"{ref.media_type}:{ref.external_id} invalid reference")
                    await self._persist_counters(run_id, counters)
                    await self._session.commit()
                    continue
                try:
                    outcome = await self._sync_one(provider, ref)
                except Exception as exc:
                    await self._session.rollback()
                    counters.failed += 1
                    errors.append(_format_item_error(ref, exc))
                    logger.warning(
                        "catalog_sync_item_failed",
                        provider=provider.name,
                        job_type=job_type,
                        run_id=str(run_id),
                        media_type=ref.media_type,
                        external_id=ref.external_id,
                        error_type=type(exc).__name__,
                        error_code=getattr(exc, "code", None),
                    )
                    await self._persist_counters(run_id, counters)
                    await self._session.commit()
                    continue

                if outcome == "created":
                    counters.created += 1
                else:
                    counters.updated += 1
                await self._persist_counters(run_id, counters)
                await self._session.commit()
        except Exception as exc:
            await self._session.rollback()
            source_failed = True
            errors.append(f"sync runner unexpected {type(exc).__name__}"[:_MAX_ERROR_ENTRY_LENGTH])
            logger.error(
                "catalog_sync_runner_failed",
                provider=provider.name,
                job_type=job_type,
                run_id=str(run_id),
                error_type=type(exc).__name__,
            )

        status = "succeeded"
        if counters.failed > 0 or source_failed or errors:
            status = "partial" if counters.created + counters.updated > 0 else "failed"
        error_summary = "; ".join(errors)[:_MAX_ERROR_SUMMARY_LENGTH] or None
        finished_at = utcnow()

        try:
            await self._session.execute(
                update(CatalogSyncRun)
                .where(CatalogSyncRun.id == run_id)
                .values(
                    status=status,
                    finished_at=finished_at,
                    error_summary=error_summary,
                    items_processed=counters.processed,
                    items_created=counters.created,
                    items_updated=counters.updated,
                    items_skipped=counters.skipped,
                    items_failed=counters.failed,
                    cursor=counters.cursor,
                )
            )
            await self._session.commit()
        except Exception as exc:
            await self._session.rollback()
            logger.error(
                "catalog_sync_finalize_failed",
                provider=provider.name,
                job_type=job_type,
                run_id=str(run_id),
                error_type=type(exc).__name__,
            )
            status = "failed"
            error_summary = f"finalize failed: {type(exc).__name__}"

        result: dict[str, Any] = {
            **base,
            "status": status,
            "run_id": str(run_id),
            "items_processed": counters.processed,
            "items_created": counters.created,
            "items_updated": counters.updated,
            "items_skipped": counters.skipped,
            "items_failed": counters.failed,
            "error_summary": error_summary,
        }
        logger.info(
            "catalog_sync_finished",
            provider=provider.name,
            job_type=job_type,
            run_id=str(run_id),
            status=status,
            items_processed=counters.processed,
            items_created=counters.created,
            items_updated=counters.updated,
            items_skipped=counters.skipped,
            items_failed=counters.failed,
        )
        return result

    async def _create_run(
        self,
        *,
        provider_name: str,
        job_type: JobType,
        triggered_by_user_id: uuid.UUID | None,
    ) -> uuid.UUID:
        run = CatalogSyncRun(
            provider=provider_name,
            job_type=job_type,
            status="running",
            triggered_by_user_id=triggered_by_user_id,
            started_at=utcnow(),
        )
        self._session.add(run)
        try:
            await self._session.commit()
        except IntegrityError as exc:
            await self._session.rollback()
            existing = await self._session.execute(
                select(CatalogSyncRun.id)
                .where(
                    CatalogSyncRun.provider == provider_name,
                    CatalogSyncRun.job_type == job_type,
                    CatalogSyncRun.status == "running",
                )
                .limit(1)
            )
            if existing.scalar_one_or_none() is not None:
                raise SyncAlreadyRunningError from exc
            raise
        return run.id

    async def _persist_counters(self, run_id: uuid.UUID, counters: _Counters) -> None:
        await self._session.execute(
            update(CatalogSyncRun)
            .where(CatalogSyncRun.id == run_id)
            .values(
                items_processed=counters.processed,
                items_created=counters.created,
                items_updated=counters.updated,
                items_skipped=counters.skipped,
                items_failed=counters.failed,
                cursor=counters.cursor,
            )
        )

    def _collect_refs(
        self,
        provider: CatalogProvider,
        job_type: Literal["full", "incremental"],
    ) -> tuple[list[ProviderTitleRef], list[str], bool]:
        refs: list[ProviderTitleRef] = []
        errors: list[str] = []
        failed = False
        lists = _FULL_LISTS if job_type == "full" else _INCREMENTAL_LISTS
        max_pages = self._settings.tmdb_sync_pages if job_type == "full" else 1
        for media_type in _MEDIA_TYPES:
            for list_name in lists:
                for page in range(1, max_pages + 1):
                    try:
                        page_result = provider.fetch_list(media_type, list_name, page)
                    except ProviderError as exc:
                        errors.append(_format_source_error(media_type, list_name, page, exc))
                        failed = True
                        break
                    except Exception as exc:
                        errors.append(_format_source_error(media_type, list_name, page, exc))
                        failed = True
                        break
                    refs.extend(page_result.items)
                    if page >= page_result.total_pages:
                        break
        return refs, errors, failed

    async def _load_refresh_refs(self, provider_name: str) -> list[ProviderTitleRef]:
        rows = (
            await self._session.execute(
                select(TitleExternalId.media_type, TitleExternalId.external_id)
                .where(TitleExternalId.provider == provider_name)
                .order_by(TitleExternalId.created_at, TitleExternalId.id)
            )
        ).all()
        refs: list[ProviderTitleRef] = []
        for media_type_value, external_id in rows:
            media_type = _as_media_type(str(media_type_value))
            if media_type is None:
                continue
            refs.append(ProviderTitleRef(media_type=media_type, external_id=str(external_id)))
        return refs

    async def _sync_one(self, provider: CatalogProvider, ref: ProviderTitleRef) -> str:
        provider_title = provider.fetch_title(ref.media_type, ref.external_id)
        if (
            provider_title.media_type != ref.media_type
            or provider_title.external_id != ref.external_id
        ):
            raise ProviderPayloadError("Provider response does not match requested title.")

        now = utcnow()
        existing, existed = await self._find_title(provider.name, ref)
        if existing is None:
            title = Title(
                kind=ref.media_type,
                slug=title_slug(
                    original_title=provider_title.original_title,
                    media_type=ref.media_type,
                    external_id=ref.external_id,
                ),
                original_title=provider_title.original_title,
                original_language=provider_title.original_language,
                status=provider_title.status,
                first_release_date=provider_title.first_release_date,
                popularity=provider_title.popularity,
                vote_average=provider_title.vote_average,
                vote_count=provider_title.vote_count,
                poster_url=provider_title.poster_url,
                backdrop_url=provider_title.backdrop_url,
                last_synced_at=now,
            )
            self._session.add(title)
            await self._session.flush()
        else:
            title = existing
            if title.kind != ref.media_type:
                raise ProviderPayloadError("Existing title kind does not match provider media.")
            title.original_title = provider_title.original_title
            title.original_language = provider_title.original_language
            title.status = provider_title.status
            title.first_release_date = provider_title.first_release_date
            title.popularity = provider_title.popularity
            title.vote_average = provider_title.vote_average
            title.vote_count = provider_title.vote_count
            title.poster_url = provider_title.poster_url
            title.backdrop_url = provider_title.backdrop_url
            title.last_synced_at = now

        await self._sync_subtype(title, provider_title)
        await self._sync_title_translations(title, provider_title)
        await self._sync_genres(title, provider_title)
        await self._sync_credits(title, provider_title)
        await self._sync_videos(title, provider_title)
        await self._sync_external_ids(title, ref, provider.name, provider_title, now)
        await self._sync_external_rating(title, provider.name, ref, provider_title, now)
        if ref.media_type == "tv_show":
            await self._sync_seasons(provider, title, ref.external_id, provider_title)
        await self._session.flush()
        return "updated" if existed else "created"

    async def _find_title(
        self,
        provider_name: str,
        ref: ProviderTitleRef,
    ) -> tuple[Title | None, bool]:
        stmt = (
            select(Title)
            .join(TitleExternalId, TitleExternalId.title_id == Title.id)
            .where(
                TitleExternalId.provider == provider_name,
                TitleExternalId.media_type == ref.media_type,
                TitleExternalId.external_id == ref.external_id,
            )
            .limit(1)
        )
        title = (await self._session.execute(stmt)).scalar_one_or_none()
        if title is None:
            return None, False
        existed = True
        seen = {title.id}
        while title.merged_into_title_id is not None:
            if title.merged_into_title_id in seen:
                break
            target = await self._session.get(Title, title.merged_into_title_id)
            if target is None:
                break
            seen.add(target.id)
            title = target
        return title, existed

    async def _sync_subtype(self, title: Title, provider_title: ProviderTitle) -> None:
        if title.kind == "movie":
            movie = await self._session.get(Movie, title.id)
            if movie is None:
                movie = Movie(title_id=title.id)
                self._session.add(movie)
            movie.runtime_minutes = provider_title.runtime_minutes
            movie.budget = provider_title.budget
            movie.revenue = provider_title.revenue
        else:
            tv_show = await self._session.get(TvShow, title.id)
            created = tv_show is None
            if tv_show is None:
                tv_show = TvShow(title_id=title.id)
                self._session.add(tv_show)
            tv_show.last_air_date = provider_title.last_air_date
            tv_show.number_of_seasons = provider_title.number_of_seasons
            tv_show.number_of_episodes = provider_title.number_of_episodes
            tv_show.in_production = provider_title.in_production
            if created:
                # Season rows reference tv_shows.title_id. Flush the new subtype
                # row now so a title that reuses already-synced genres and people
                # (causing no other intermediate flush) cannot insert seasons ahead
                # of it and violate the foreign key.
                await self._session.flush()

    async def _sync_title_translations(
        self,
        title: Title,
        provider_title: ProviderTitle,
    ) -> None:
        for translation in provider_title.translations:
            await self._upsert_title_translation(title.id, translation)

    async def _upsert_title_translation(
        self,
        title_id: uuid.UUID,
        translation: ProviderTitleTranslation,
    ) -> None:
        locale = translation.locale.strip().lower()
        if not locale or len(locale) > 10 or not translation.title.strip():
            return
        current = await self._session.get(
            TitleTranslation,
            {"title_id": title_id, "locale": locale},
        )
        if current is None:
            current = TitleTranslation(
                title_id=title_id,
                locale=locale,
                title=translation.title[:500],
            )
            self._session.add(current)
        current.title = translation.title[:500]
        current.overview = translation.overview
        current.tagline = translation.tagline[:500] if translation.tagline is not None else None

    async def _sync_genres(self, title: Title, provider_title: ProviderTitle) -> None:
        desired_ids: dict[uuid.UUID, Genre] = {}
        for provider_genre in provider_title.genres:
            definition = resolve_tmdb_genre(provider_genre.external_id, provider_genre.name)
            genre = (
                await self._session.execute(select(Genre).where(Genre.slug == definition.slug))
            ).scalar_one_or_none()
            if genre is None:
                genre = Genre(slug=definition.slug)
                self._session.add(genre)
                await self._session.flush()
            await self._upsert_genre_translation(genre.id, "en", definition.name_en)
            await self._upsert_genre_translation(genre.id, "fa", definition.name_fa)
            desired_ids[genre.id] = genre

        existing_rows = (
            (await self._session.execute(select(TitleGenre).where(TitleGenre.title_id == title.id)))
            .scalars()
            .all()
        )
        existing_ids = {row.genre_id for row in existing_rows}
        for row in existing_rows:
            if row.genre_id not in desired_ids:
                await self._session.delete(row)
        for genre_id in desired_ids:
            if genre_id not in existing_ids:
                self._session.add(TitleGenre(title_id=title.id, genre_id=genre_id))

    async def _upsert_genre_translation(
        self,
        genre_id: uuid.UUID,
        locale: str,
        name: str,
    ) -> None:
        current = await self._session.get(
            GenreTranslation,
            {"genre_id": genre_id, "locale": locale},
        )
        if current is None:
            self._session.add(GenreTranslation(genre_id=genre_id, locale=locale, name=name[:120]))
            await self._session.flush()
        else:
            current.name = name[:120]

    async def _sync_credits(self, title: Title, provider_title: ProviderTitle) -> None:
        desired: dict[tuple[uuid.UUID, str, str, str], tuple[ProviderCredit, uuid.UUID]] = {}
        person_cache: dict[str, Person] = {}
        for credit in provider_title.credits:
            if credit.credit_type not in {"cast", "crew"}:
                raise ProviderPayloadError("Unsupported credit type in provider data.")
            if credit.credit_type == "crew" and not (credit.job and credit.job.strip()):
                raise ProviderPayloadError("Crew credit from provider is missing a job.")
            job = None if credit.credit_type == "cast" else credit.job
            person = person_cache.get(credit.person_external_id)
            if person is None:
                person = await self._upsert_person(credit)
                person_cache[credit.person_external_id] = person
            key: tuple[uuid.UUID, str, str, str] = (
                person.id,
                credit.credit_type,
                job or "",
                credit.character_name or "",
            )
            desired[key] = (credit, person.id)

        existing_credits = (
            (await self._session.execute(select(Credit).where(Credit.title_id == title.id)))
            .scalars()
            .all()
        )
        existing_by_key: dict[tuple[uuid.UUID, str, str, str], Credit] = {}
        for existing_row in existing_credits:
            row_key: tuple[uuid.UUID, str, str, str] = (
                existing_row.person_id,
                existing_row.credit_type,
                existing_row.job or "",
                existing_row.character_name or "",
            )
            if row_key in desired:
                existing_by_key[row_key] = existing_row
            else:
                await self._session.delete(existing_row)

        for key, (credit, person_id) in desired.items():
            row = existing_by_key.get(key)
            if row is None:
                row = Credit(
                    title_id=title.id,
                    person_id=person_id,
                    credit_type=credit.credit_type,
                    character_name=credit.character_name,
                    job=credit.job if credit.credit_type == "crew" else None,
                    department=credit.department,
                    billing_order=(
                        _safe_smallint(credit.billing_order)
                        if credit.credit_type == "cast"
                        else None
                    ),
                )
                self._session.add(row)
            else:
                row.department = credit.department
                row.billing_order = (
                    _safe_smallint(credit.billing_order) if credit.credit_type == "cast" else None
                )

    async def _upsert_person(self, credit: ProviderCredit) -> Person:
        slug = person_slug(credit.person_external_id)
        person = (
            await self._session.execute(select(Person).where(Person.slug == slug))
        ).scalar_one_or_none()
        if person is None:
            person = Person(
                slug=slug,
                original_name=credit.name[:300],
                known_for_department=credit.known_for_department,
                profile_url=credit.profile_url,
                popularity=credit.popularity,
            )
            self._session.add(person)
            await self._session.flush()
            return person
        person.original_name = credit.name[:300]
        if credit.known_for_department is not None:
            person.known_for_department = credit.known_for_department
        if credit.profile_url is not None:
            person.profile_url = credit.profile_url
        person.popularity = credit.popularity
        return person

    async def _sync_videos(self, title: Title, provider_title: ProviderTitle) -> None:
        desired: dict[str, ProviderVideo] = {}
        for video in provider_title.videos:
            if video.provider != "youtube" or not video.is_official:
                continue
            if not _YOUTUBE_KEY.fullmatch(video.external_video_id):
                raise ProviderPayloadError("Provider returned an invalid YouTube video id.")
            video_type = video.video_type if video.video_type in _ALLOWED_VIDEO_TYPES else "other"
            desired[video.external_video_id] = ProviderVideo(
                provider=video.provider,
                external_video_id=video.external_video_id,
                video_type=video_type,
                name=video.name,
                language=video.language,
                is_official=video.is_official,
                published_at=video.published_at,
                thumbnail_url=video.thumbnail_url,
            )

        existing_for_title = (
            (
                await self._session.execute(
                    select(TitleVideo).where(
                        TitleVideo.title_id == title.id,
                        TitleVideo.provider == "youtube",
                    )
                )
            )
            .scalars()
            .all()
        )
        existing_by_key = {row.external_video_id: row for row in existing_for_title}

        owned_elsewhere: set[str] = set()
        if desired:
            owned_elsewhere = set(
                (
                    await self._session.execute(
                        select(TitleVideo.external_video_id).where(
                            TitleVideo.provider == "youtube",
                            TitleVideo.external_video_id.in_(desired),
                            TitleVideo.title_id != title.id,
                        )
                    )
                )
                .scalars()
                .all()
            )

        for key, video in desired.items():
            if key in owned_elsewhere:
                continue
            row = existing_by_key.get(key)
            if row is None:
                self._session.add(
                    TitleVideo(
                        title_id=title.id,
                        provider=video.provider,
                        external_video_id=video.external_video_id,
                        video_type=video.video_type,
                        name=video.name,
                        language=video.language,
                        is_official=video.is_official,
                        published_at=video.published_at,
                        thumbnail_url=video.thumbnail_url,
                    )
                )
            else:
                row.title_id = title.id
                row.video_type = video.video_type
                row.name = video.name
                row.language = video.language
                row.is_official = video.is_official
                row.published_at = video.published_at
                row.thumbnail_url = video.thumbnail_url

        for row in existing_for_title:
            if row.external_video_id not in desired:
                await self._session.delete(row)

    async def _sync_external_ids(
        self,
        title: Title,
        ref: ProviderTitleRef,
        provider_name: str,
        provider_title: ProviderTitle,
        now: datetime,
    ) -> None:
        tmdb_url = _tmdb_source_url(ref.media_type, ref.external_id)
        tmdb_row = (
            await self._session.execute(
                select(TitleExternalId).where(
                    TitleExternalId.provider == provider_name,
                    TitleExternalId.media_type == ref.media_type,
                    TitleExternalId.external_id == ref.external_id,
                )
            )
        ).scalar_one_or_none()
        if tmdb_row is None:
            self._session.add(
                TitleExternalId(
                    title_id=title.id,
                    provider=provider_name,
                    media_type=ref.media_type,
                    external_id=ref.external_id,
                    source_url=tmdb_url,
                    last_synced_at=now,
                )
            )
        else:
            tmdb_row.source_url = tmdb_url
            tmdb_row.last_synced_at = now

        if provider_title.imdb_id is None:
            return
        imdb_url = _imdb_source_url(provider_title.imdb_id)
        imdb_row = (
            await self._session.execute(
                select(TitleExternalId).where(
                    TitleExternalId.provider == "imdb",
                    TitleExternalId.media_type == ref.media_type,
                    TitleExternalId.external_id == provider_title.imdb_id,
                )
            )
        ).scalar_one_or_none()
        if imdb_row is not None:
            if imdb_row.title_id == title.id:
                imdb_row.source_url = imdb_url
                imdb_row.last_synced_at = now
            return
        existing_for_title = (
            await self._session.execute(
                select(TitleExternalId).where(
                    TitleExternalId.title_id == title.id,
                    TitleExternalId.provider == "imdb",
                    TitleExternalId.media_type == ref.media_type,
                )
            )
        ).scalar_one_or_none()
        if existing_for_title is None:
            self._session.add(
                TitleExternalId(
                    title_id=title.id,
                    provider="imdb",
                    media_type=ref.media_type,
                    external_id=provider_title.imdb_id,
                    source_url=imdb_url,
                    last_synced_at=now,
                )
            )
        else:
            existing_for_title.external_id = provider_title.imdb_id
            existing_for_title.source_url = imdb_url
            existing_for_title.last_synced_at = now

    async def _sync_external_rating(
        self,
        title: Title,
        provider_name: str,
        ref: ProviderTitleRef,
        provider_title: ProviderTitle,
        now: datetime,
    ) -> None:
        source_url = _tmdb_source_url(ref.media_type, ref.external_id)
        rating = (
            await self._session.execute(
                select(TitleExternalRating).where(
                    TitleExternalRating.title_id == title.id,
                    TitleExternalRating.provider == provider_name,
                )
            )
        ).scalar_one_or_none()
        max_score = Decimal("10")
        if rating is None:
            rating = TitleExternalRating(
                title_id=title.id,
                provider=provider_name,
                score=provider_title.vote_average,
                max_score=max_score,
                vote_count=provider_title.vote_count,
                source_url=source_url,
                fetched_at=now,
            )
            self._session.add(rating)
            return
        rating.score = provider_title.vote_average
        rating.max_score = max_score
        rating.vote_count = provider_title.vote_count
        rating.source_url = source_url
        rating.fetched_at = now

    async def _sync_seasons(
        self,
        provider: CatalogProvider,
        title: Title,
        external_id: str,
        provider_title: ProviderTitle,
    ) -> None:
        for season_ref in provider_title.seasons:
            if season_ref.season_number < 0:
                raise ProviderPayloadError("Provider returned a negative season number.")
            season_data = provider.fetch_season(external_id, season_ref.season_number)
            if season_data.season_number != season_ref.season_number:
                raise ProviderPayloadError("Provider season response does not match request.")
            season = await self._upsert_season(title, season_ref.season_number, season_data)
            await self._sync_season_translations(season.id, season_data.translations)
            await self._sync_episodes(season, season_data.episodes)

    async def _upsert_season(
        self,
        title: Title,
        season_number: int,
        season_data: ProviderSeason,
    ) -> Season:
        season = (
            await self._session.execute(
                select(Season).where(
                    Season.title_id == title.id,
                    Season.season_number == season_number,
                )
            )
        ).scalar_one_or_none()
        air_date = season_data.air_date
        episode_count = season_data.episode_count
        poster_url = season_data.poster_url
        if season is None:
            season = Season(
                title_id=title.id,
                season_number=season_number,
                air_date=air_date,
                episode_count=episode_count,
                poster_url=poster_url,
            )
            self._session.add(season)
            await self._session.flush()
            return season
        if air_date is not None:
            season.air_date = air_date
        if episode_count is not None:
            season.episode_count = episode_count
        if poster_url is not None:
            season.poster_url = poster_url
        return season

    async def _sync_season_translations(
        self,
        season_id: uuid.UUID,
        translations: tuple[ProviderTextTranslation, ...],
    ) -> None:
        for translation in translations:
            locale = translation.locale.strip().lower()
            if not locale or len(locale) > 10 or not translation.text.strip():
                continue
            existing = await self._session.get(
                SeasonTranslation,
                {"season_id": season_id, "locale": locale},
            )
            if existing is None:
                self._session.add(
                    SeasonTranslation(
                        season_id=season_id,
                        locale=locale,
                        name=translation.text[:300],
                        overview=translation.overview,
                    )
                )
            else:
                existing.name = translation.text[:300]
                existing.overview = translation.overview

    async def _sync_episodes(
        self,
        season: Season,
        episodes: tuple[ProviderEpisode, ...],
    ) -> None:
        desired: dict[int, ProviderEpisode] = {}
        for episode in episodes:
            if episode.episode_number < 1:
                raise ProviderPayloadError("Provider returned a non-positive episode number.")
            desired.setdefault(episode.episode_number, episode)

        existing_rows = (
            (await self._session.execute(select(Episode).where(Episode.season_id == season.id)))
            .scalars()
            .all()
        )
        existing_by_number = {row.episode_number: row for row in existing_rows}
        for existing_row in existing_rows:
            if existing_row.episode_number not in desired:
                await self._session.delete(existing_row)

        for number, episode in desired.items():
            episode_row = existing_by_number.get(number)
            if episode_row is None:
                episode_row = Episode(
                    season_id=season.id,
                    episode_number=number,
                    air_date=episode.air_date,
                    runtime_minutes=episode.runtime_minutes,
                    still_url=episode.still_url,
                )
                self._session.add(episode_row)
                await self._session.flush()
            else:
                episode_row.air_date = episode.air_date
                episode_row.runtime_minutes = episode.runtime_minutes
                episode_row.still_url = episode.still_url
            await self._sync_episode_translations(episode_row.id, episode.translations)

    async def _sync_episode_translations(
        self,
        episode_id: uuid.UUID,
        translations: tuple[ProviderTextTranslation, ...],
    ) -> None:
        for translation in translations:
            locale = translation.locale.strip().lower()
            if not locale or len(locale) > 10 or not translation.text.strip():
                continue
            existing = await self._session.get(
                EpisodeTranslation,
                {"episode_id": episode_id, "locale": locale},
            )
            if existing is None:
                self._session.add(
                    EpisodeTranslation(
                        episode_id=episode_id,
                        locale=locale,
                        name=translation.text[:300],
                        overview=translation.overview,
                    )
                )
            else:
                existing.name = translation.text[:300]
                existing.overview = translation.overview


async def run_catalog_sync(
    session: AsyncSession,
    settings: Settings,
    job_type: JobType,
    *,
    provider: CatalogProvider | None = None,
    triggered_by_user_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    resolved_provider = provider or create_tmdb_provider(settings)
    service = CatalogSyncService(session, settings)
    return await service.sync(
        resolved_provider,
        job_type,
        triggered_by_user_id=triggered_by_user_id,
    )


__all__ = [
    "CatalogSyncService",
    "JobType",
    "SyncAlreadyRunningError",
    "run_catalog_sync",
]
