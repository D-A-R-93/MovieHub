from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.core.time import utcnow
from app.integrations.streaming import (
    PartnerAdapterRegistry,
    PartnerPlaybackSession,
    get_default_partner_registry,
)
from app.main import create_app
from app.modules.catalog.models import Title
from app.modules.streaming.models import Subtitle
from tests.integration.helpers import (
    execute_sql,
    fetch_all,
    register_user,
)
from tests.integration.streaming_helpers import (
    TMDB_HOST_LINK_MOVIE,
    TMDB_HOST_LINK_MOVIE_DE,
    TMDB_HOST_LINK_TV,
    catalog_ids,
    run_service,
    seed_catalog,
)

pytestmark = pytest.mark.integration

CACHE_CONTROL = "public, max-age=60"
SUBS_HOST = "subs.fixture.test"
FIGHT_CLUB_SLUG = "fight-club-movie-550"
BREAKING_BAD_SLUG = "breaking-bad-tv-1399"


def _assert_error(
    response: Any,
    *,
    status_code: int,
    code: str,
    message: str | None = None,
) -> None:
    assert response.status_code == status_code, response.text
    body = response.json()
    assert body["error"]["code"] == code
    assert body["error"]["message"]
    if message is not None:
        assert body["error"]["message"] == message
    assert body["error"]["request_id"]
    assert response.headers["cache-control"] == "no-store"


def _insert_source(
    settings: Settings,
    *,
    provider_id: str,
    title_id: str,
    region: str = "US",
    offer_type: str = "flatrate",
    quality: str = "unknown",
    deep_link_url: str = TMDB_HOST_LINK_MOVIE,
    season_id: str | None = None,
    episode_id: str | None = None,
    is_active: bool = True,
) -> None:
    execute_sql(
        settings.database_url,
        "INSERT INTO streaming_sources (provider_id, title_id, season_id, episode_id, "
        "region, offer_type, quality, deep_link_url, is_active) VALUES "
        "(CAST(:provider_id AS uuid), CAST(:title_id AS uuid), CAST(:season_id AS uuid), "
        "CAST(:episode_id AS uuid), :region, :offer_type, :quality, :deep_link_url, "
        ":is_active)",
        {
            "provider_id": provider_id,
            "title_id": title_id,
            "season_id": season_id,
            "episode_id": episode_id,
            "region": region,
            "offer_type": offer_type,
            "quality": quality,
            "deep_link_url": deep_link_url,
            "is_active": is_active,
        },
    )


def _provider_ids(settings: Settings) -> dict[str, str]:
    return {
        row["slug"]: row["id"]
        for row in fetch_all(settings.database_url, "SELECT id, slug FROM streaming_providers")
    }


async def _get_title(session: Any, slug: str) -> Title:
    return (await session.execute(select(Title).where(Title.slug == slug))).scalar_one()


def _setup_region_offer_data(settings: Settings) -> None:
    ids = catalog_ids(settings)
    today = utcnow().date()

    async def setup(service: Any, session: Any) -> None:
        fight_club = await _get_title(session, FIGHT_CLUB_SLUG)
        netflix = await service.ensure_provider(slug="netflix", name="Netflix")
        amazon = await service.ensure_provider(slug="amazon", name="Amazon")
        await service.ensure_provider(
            slug="inactive-provider",
            name="Inactive Provider",
            is_active=False,
        )
        await service.add_source(
            provider=netflix,
            title=fight_club,
            region="US",
            offer_type="flatrate",
            quality="hd",
            deep_link_url=TMDB_HOST_LINK_MOVIE,
        )
        await service.add_source(
            provider=netflix,
            title=fight_club,
            region="US",
            offer_type="rent",
            quality="sd",
            deep_link_url="https://www.themoviedb.org/movie/550/watch?locale=US&rent=1",
        )
        await service.add_source(
            provider=amazon,
            title=fight_club,
            region="US",
            offer_type="buy",
            quality="unknown",
            deep_link_url="https://www.themoviedb.org/movie/550/watch?locale=US&buy=1",
        )
        await service.add_source(
            provider=netflix,
            title=fight_club,
            region="DE",
            offer_type="flatrate",
            quality="unknown",
            deep_link_url=TMDB_HOST_LINK_MOVIE_DE,
        )
        await service.add_source(
            provider=amazon,
            title=fight_club,
            region="US",
            offer_type="flatrate",
            quality="hd",
            deep_link_url="https://www.themoviedb.org/movie/550/watch?locale=US&expired=1",
            available_to=today - timedelta(days=1),
        )
        await service.add_source(
            provider=amazon,
            title=fight_club,
            region="US",
            offer_type="rent",
            quality="hd",
            deep_link_url="https://www.themoviedb.org/movie/550/watch?locale=US&future=1",
            available_from=today + timedelta(days=1),
        )
        await service.add_source(
            provider=netflix,
            title=fight_club,
            region="US",
            offer_type="flatrate",
            quality="uhd",
            deep_link_url="https://www.themoviedb.org/movie/550/watch?locale=US&inactive=1",
            is_active=False,
        )

    run_service(settings, setup)
    provider_ids = _provider_ids(settings)
    # Bypass service validation to prove the read path also drops unvalidated
    # links that reached the database through another path.
    _insert_source(
        settings,
        provider_id=provider_ids["netflix"],
        title_id=ids["fight_club"]["id"],
        offer_type="ads",
        quality="hd",
        deep_link_url="https://evil.example/movie/550",
    )
    # The service refuses sources for inactive providers, so insert one
    # directly to prove the read path filters inactive providers too.
    _insert_source(
        settings,
        provider_id=provider_ids["inactive-provider"],
        title_id=ids["fight_club"]["id"],
        offer_type="flatrate",
        quality="hd",
        deep_link_url=("https://www.themoviedb.org/movie/550/watch?locale=US&inactive-provider=1"),
    )


def test_availability_filters_regions_offers_quality_and_windows(
    auth_settings: Settings,
) -> None:
    seed_catalog(auth_settings)
    _setup_region_offer_data(auth_settings)

    with TestClient(create_app(auth_settings)) as client:
        response = client.get(f"/api/v1/titles/{FIGHT_CLUB_SLUG}/availability")

        assert response.status_code == 200, response.text
        assert response.headers["cache-control"] == CACHE_CONTROL
        body = response.json()
        assert body["region"] == "US"
        assert [
            (item["provider"]["name"], item["offer_type"], item["quality"])
            for item in body["items"]
        ] == [
            ("Amazon", "buy", "unknown"),
            ("Netflix", "flatrate", "hd"),
            ("Netflix", "rent", "sd"),
        ]
        first = body["items"][0]
        assert first["region"] == "US"
        assert first["deep_link_url"] == (
            "https://www.themoviedb.org/movie/550/watch?locale=US&buy=1"
        )
        assert first["available_from"] is None
        assert first["available_to"] is None
        assert first["last_verified_at"] is not None
        assert first["provider"] == {
            "id": first["provider"]["id"],
            "slug": "amazon",
            "name": "Amazon",
            "logo_url": None,
            "homepage_url": None,
            "integration_type": "deep_link",
        }
        for item in body["items"]:
            assert item["playback"] == {
                "mode": "deep_link",
                "playable": True,
                "embed_allowed": False,
                "watch_party_allowed": False,
                "session_required": False,
            }

        by_region = client.get(
            f"/api/v1/titles/{FIGHT_CLUB_SLUG}/availability",
            params={"region": "DE"},
        )
        assert by_region.status_code == 200, by_region.text
        assert [
            (item["provider"]["slug"], item["deep_link_url"]) for item in by_region.json()["items"]
        ] == [("netflix", TMDB_HOST_LINK_MOVIE_DE)]
        empty_region = client.get(
            f"/api/v1/titles/{FIGHT_CLUB_SLUG}/availability",
            params={"region": "IR"},
        )
        assert empty_region.status_code == 200
        assert empty_region.json()["items"] == []

        flatrate = client.get(
            f"/api/v1/titles/{FIGHT_CLUB_SLUG}/availability",
            params={"offer_type": "flatrate"},
        )
        assert [(i["provider"]["slug"], i["quality"]) for i in flatrate.json()["items"]] == [
            ("netflix", "hd")
        ]
        hd = client.get(
            f"/api/v1/titles/{FIGHT_CLUB_SLUG}/availability",
            params={"quality": "hd"},
        )
        assert [(i["provider"]["slug"], i["offer_type"]) for i in hd.json()["items"]] == [
            ("netflix", "flatrate")
        ]
        combo = client.get(
            f"/api/v1/titles/{FIGHT_CLUB_SLUG}/availability",
            params={"offer_type": "flatrate", "quality": "sd"},
        )
        assert combo.json()["items"] == []

    # The default region comes from server-side settings.
    de_first = auth_settings.model_copy(update={"streaming_regions": ["DE", "US"]})
    with TestClient(create_app(de_first)) as client:
        response = client.get(f"/api/v1/titles/{FIGHT_CLUB_SLUG}/availability")
        assert response.status_code == 200
        assert response.json()["region"] == "DE"
        assert [item["provider"]["slug"] for item in response.json()["items"]] == ["netflix"]


def test_availability_query_validation_errors(auth_settings: Settings) -> None:
    seed_catalog(auth_settings)

    with TestClient(create_app(auth_settings)) as client:
        _assert_error(
            client.get(
                f"/api/v1/titles/{FIGHT_CLUB_SLUG}/availability",
                params={"region": "us"},
            ),
            status_code=422,
            code="validation_error",
        )
        _assert_error(
            client.get(
                f"/api/v1/titles/{FIGHT_CLUB_SLUG}/availability",
                params={"offer_type": "stream"},
            ),
            status_code=422,
            code="validation_error",
        )
        _assert_error(
            client.get(
                f"/api/v1/titles/{FIGHT_CLUB_SLUG}/availability",
                params={"quality": "8k"},
            ),
            status_code=422,
            code="validation_error",
        )
        _assert_error(
            client.get("/api/v1/titles/does-not-exist/availability"),
            status_code=404,
            code="not_found",
            message="Title not found.",
        )


def test_availability_tv_season_and_episode_targets(auth_settings: Settings) -> None:
    seed_catalog(auth_settings)
    ids = catalog_ids(auth_settings)
    season_one_id = ids["seasons"][0]["id"]
    season_two_id = ids["seasons"][1]["id"]
    episode_one_id = ids["episodes"][0]["id"]
    episode_two_id = ids["episodes"][1]["id"]

    async def setup(service: Any, session: Any) -> None:
        breaking_bad = await _get_title(session, BREAKING_BAD_SLUG)
        netflix = await service.ensure_provider(slug="netflix", name="Netflix")
        amazon = await service.ensure_provider(slug="amazon", name="Amazon")
        await service.add_source(
            provider=netflix,
            title=breaking_bad,
            region="US",
            offer_type="flatrate",
            quality="hd",
            deep_link_url=TMDB_HOST_LINK_TV,
        )
        await service.add_source(
            provider=netflix,
            title=breaking_bad,
            region="US",
            offer_type="rent",
            quality="hd",
            deep_link_url=f"{TMDB_HOST_LINK_TV}&s1=1",
            season_id=uuid.UUID(season_one_id),
        )
        await service.add_source(
            provider=amazon,
            title=breaking_bad,
            region="US",
            offer_type="buy",
            quality="hd",
            deep_link_url=f"{TMDB_HOST_LINK_TV}&e1=1",
            episode_id=uuid.UUID(episode_one_id),
        )
        await service.add_source(
            provider=amazon,
            title=breaking_bad,
            region="US",
            offer_type="rent",
            quality="unknown",
            deep_link_url=f"{TMDB_HOST_LINK_TV}&s2=1",
            season_id=uuid.UUID(season_two_id),
        )

    run_service(auth_settings, setup)

    with TestClient(create_app(auth_settings)) as client:
        base = f"/api/v1/titles/{BREAKING_BAD_SLUG}/availability"
        title_level = client.get(base)
        assert title_level.status_code == 200, title_level.text
        assert [i["offer_type"] for i in title_level.json()["items"]] == ["flatrate"]

        season_one = client.get(base, params={"season_id": season_one_id})
        assert season_one.status_code == 200, season_one.text
        assert sorted(i["offer_type"] for i in season_one.json()["items"]) == [
            "flatrate",
            "rent",
        ]
        assert {i["deep_link_url"] for i in season_one.json()["items"]} == {
            TMDB_HOST_LINK_TV,
            f"{TMDB_HOST_LINK_TV}&s1=1",
        }

        season_two = client.get(base, params={"season_id": season_two_id})
        assert sorted(
            (i["provider"]["slug"], i["offer_type"]) for i in season_two.json()["items"]
        ) == [("amazon", "rent"), ("netflix", "flatrate")]

        episode_one = client.get(base, params={"episode_id": episode_one_id})
        assert sorted(i["offer_type"] for i in episode_one.json()["items"]) == [
            "buy",
            "flatrate",
        ]
        episode_two = client.get(base, params={"episode_id": episode_two_id})
        assert [i["offer_type"] for i in episode_two.json()["items"]] == ["flatrate"]

        _assert_error(
            client.get(
                base,
                params={"season_id": season_one_id, "episode_id": episode_one_id},
            ),
            status_code=422,
            code="validation_error",
            message="Specify either season_id or episode_id, not both.",
        )
        _assert_error(
            client.get(
                f"/api/v1/titles/{FIGHT_CLUB_SLUG}/availability",
                params={"season_id": season_one_id},
            ),
            status_code=404,
            code="not_found",
            message="Season not found.",
        )
        _assert_error(
            client.get(
                f"/api/v1/titles/{FIGHT_CLUB_SLUG}/availability",
                params={"episode_id": episode_one_id},
            ),
            status_code=404,
            code="not_found",
            message="Episode not found.",
        )
        _assert_error(
            client.get(base, params={"season_id": str(uuid.uuid4())}),
            status_code=404,
            code="not_found",
            message="Season not found.",
        )
        _assert_error(
            client.get(base, params={"episode_id": str(uuid.uuid4())}),
            status_code=404,
            code="not_found",
            message="Episode not found.",
        )
        _assert_error(
            client.get(base, params={"season_id": "not-a-uuid"}),
            status_code=422,
            code="validation_error",
        )


def test_availability_rights_policy_watch_party_and_partner_fail_closed(
    auth_settings: Settings,
) -> None:
    seed_catalog(auth_settings)
    allowlisted = auth_settings.model_copy(
        update={"streaming_watch_party_allowed_slugs": ["watchable", "fixture-partner"]}
    )

    async def setup(service: Any, session: Any) -> None:
        fight_club = await _get_title(session, FIGHT_CLUB_SLUG)
        watchable = await service.ensure_provider(
            slug="watchable",
            name="Watchable",
            watch_party_allowed=True,
        )
        plain = await service.ensure_provider(slug="plain", name="Plain")
        manual = await service.ensure_provider(
            slug="manual",
            name="Manual",
            integration_type="manual",
            watch_party_allowed=True,
        )
        await service.ensure_provider(
            slug="fixture-partner",
            name="Fixture Partner",
            integration_type="partner_api",
            watch_party_allowed=True,
        )
        await service.add_source(
            provider=watchable,
            title=fight_club,
            region="US",
            offer_type="flatrate",
            quality="hd",
            deep_link_url=TMDB_HOST_LINK_MOVIE,
        )
        await service.add_source(
            provider=plain,
            title=fight_club,
            region="US",
            offer_type="rent",
            quality="hd",
            deep_link_url="https://www.themoviedb.org/movie/550/watch?locale=US&rent=1",
        )
        await service.add_source(
            provider=manual,
            title=fight_club,
            region="US",
            offer_type="buy",
            quality="unknown",
            deep_link_url="https://www.themoviedb.org/movie/550/watch?locale=US&buy=1",
        )

    run_service(allowlisted, setup)
    ids = catalog_ids(allowlisted)
    provider_ids = _provider_ids(allowlisted)
    # Partner sessions require a configured server-side adapter; the service
    # refuses to attach a source to an unconfigured partner, so insert a legacy
    # row directly to prove the read path fails closed.
    _insert_source(
        allowlisted,
        provider_id=provider_ids["fixture-partner"],
        title_id=ids["fight_club"]["id"],
        offer_type="flatrate",
        quality="uhd",
        deep_link_url="https://www.themoviedb.org/movie/550/watch?locale=US&partner=1",
    )

    with TestClient(create_app(auth_settings)) as client:
        response = client.get(f"/api/v1/titles/{FIGHT_CLUB_SLUG}/availability")
        assert response.status_code == 200, response.text
        items = response.json()["items"]
        assert [(i["provider"]["slug"], i["offer_type"]) for i in items] == [
            ("manual", "buy"),
            ("plain", "rent"),
            ("watchable", "flatrate"),
        ]
        for item in items:
            assert item["playback"]["mode"] in {"deep_link", "manual"}
            assert item["playback"]["playable"] is True
            assert item["playback"]["embed_allowed"] is False
            assert item["playback"]["watch_party_allowed"] is False
            assert item["playback"]["session_required"] is False
        assert items[0]["playback"]["mode"] == "manual"

    with TestClient(create_app(allowlisted)) as client:
        response = client.get(f"/api/v1/titles/{FIGHT_CLUB_SLUG}/availability")
        assert response.status_code == 200, response.text
        by_slug = {i["provider"]["slug"]: i for i in response.json()["items"]}
        assert set(by_slug) == {"manual", "plain", "watchable"}
        assert by_slug["watchable"]["playback"]["watch_party_allowed"] is True
        assert by_slug["plain"]["playback"]["watch_party_allowed"] is False
        # Manual provider opts in at DB level but is not in the server allowlist.
        assert by_slug["manual"]["playback"]["watch_party_allowed"] is False

    # Read paths use the global default partner registry; no partner adapter
    # ships, so partner_api rows stay hidden even when database and settings
    # watch-party flags are on.
    assert get_default_partner_registry().get("fixture-partner") is None


class _FakePartnerAdapter:
    slug = "fixture-partner"

    def __init__(
        self,
        *,
        configured: bool = True,
        embed_enabled: bool = True,
        watch_party_enabled: bool = True,
        session_required: bool = True,
    ) -> None:
        self.configured = configured
        self.embed_enabled = embed_enabled
        self.watch_party_enabled = watch_party_enabled
        self.session_required = session_required

    def is_configured(self, settings: Settings) -> bool:
        return self.configured

    def create_session(
        self,
        *,
        settings: Settings,
        title_id: object,
        source_id: object,
        user_id: object,
    ) -> PartnerPlaybackSession:
        return PartnerPlaybackSession(
            provider_slug=self.slug,
            session_token="fixture-session-token",
            expires_at=datetime(2030, 1, 1, tzinfo=UTC),
        )


def _registry_with(adapter: Any) -> PartnerAdapterRegistry:
    registry = PartnerAdapterRegistry()
    registry.register(adapter)
    return registry


def _availability_with_registry(
    settings: Settings,
    registry: PartnerAdapterRegistry,
    *,
    region: str = "US",
) -> Any:
    async def call(service: Any, session: Any) -> Any:
        return await service.list_availability(FIGHT_CLUB_SLUG, region=region)

    return run_service(settings, call, registry=registry)


def test_availability_partner_api_policy_and_sessions_with_registered_adapter(
    auth_settings: Settings,
) -> None:
    seed_catalog(auth_settings)
    allowlisted = auth_settings.model_copy(
        update={"streaming_watch_party_allowed_slugs": ["fixture-partner"]}
    )
    registry = _registry_with(_FakePartnerAdapter())

    async def setup(service: Any, session: Any) -> None:
        fight_club = await _get_title(session, FIGHT_CLUB_SLUG)
        partner = await service.ensure_provider(
            slug="fixture-partner",
            name="Fixture Partner",
            integration_type="partner_api",
            watch_party_allowed=True,
        )
        await service.add_source(
            provider=partner,
            title=fight_club,
            region="US",
            offer_type="flatrate",
            quality="hd",
            deep_link_url=TMDB_HOST_LINK_MOVIE,
        )

    # With a configured adapter the service permits attaching sources.
    run_service(allowlisted, setup, registry=registry)

    payload = _availability_with_registry(allowlisted, registry)
    assert len(payload.items) == 1
    item = payload.items[0]
    assert item.provider.slug == "fixture-partner"
    assert item.provider.integration_type == "partner_api"
    assert item.playback.mode == "partner_api"
    assert item.playback.playable is True
    assert item.playback.embed_allowed is True
    assert item.playback.watch_party_allowed is True
    assert item.playback.session_required is True

    disabled_registry = _registry_with(
        _FakePartnerAdapter(
            embed_enabled=False,
            watch_party_enabled=False,
            session_required=False,
        )
    )
    payload = _availability_with_registry(allowlisted, disabled_registry)
    assert len(payload.items) == 1
    assert payload.items[0].playback.playable is True
    assert payload.items[0].playback.embed_allowed is False
    assert payload.items[0].playback.watch_party_allowed is False
    assert payload.items[0].playback.session_required is False

    # Without the server-side agreement allowlist, watch party stays denied.
    payload = _availability_with_registry(auth_settings, registry)
    assert payload.items[0].playback.watch_party_allowed is False

    # Unconfigured adapters or missing adapters fail closed and hide the item.
    unconfigured_registry = _registry_with(_FakePartnerAdapter(configured=False))
    assert _availability_with_registry(allowlisted, unconfigured_registry).items == []
    assert _availability_with_registry(allowlisted, PartnerAdapterRegistry()).items == []


def test_subtitles_row_level_licensing_and_public_metadata(
    auth_settings: Settings,
) -> None:
    settings = auth_settings.model_copy(update={"streaming_allowed_subtitle_hosts": [SUBS_HOST]})
    seed_catalog(settings)
    ids = catalog_ids(settings)

    with TestClient(create_app(settings)) as registration_client:
        registered = register_user(registration_client)
        assert registered.status_code == 201, registered.text
    uploader_id = fetch_all(settings.database_url, "SELECT id FROM users")[0]["id"]

    async def setup(service: Any, session: Any) -> None:
        fight_club = await _get_title(session, FIGHT_CLUB_SLUG)
        breaking_bad = await _get_title(session, BREAKING_BAD_SLUG)
        await service.create_subtitle(
            title=fight_club,
            source="licensed",
            source_url=f"https://{SUBS_HOST}/fight-club/en.vtt",
            language="en",
            label="English",
            format="vtt",
        )
        await service.create_subtitle(
            title=fight_club,
            source="provider",
            source_url=f"https://{SUBS_HOST}/fight-club/fa.srt",
            language="fa",
            label="فارسی",
            format="srt",
            is_sdh=True,
        )
        await service.create_subtitle(
            title=fight_club,
            source="user",
            source_url="https://uploads.fixture.test/user.vtt",
            language="en",
            label="User Upload",
            format="vtt",
            uploaded_by_user_id=uuid.UUID(uploader_id),
        )
        await service.create_subtitle(
            title=breaking_bad,
            source="provider",
            source_url=f"https://{SUBS_HOST}/breaking-bad/en.vtt",
            language="en",
            label="English",
            format="vtt",
        )
        await service.create_subtitle(
            title=breaking_bad,
            source="licensed",
            source_url=f"https://{SUBS_HOST}/breaking-bad/s01e01/en.vtt",
            language="en",
            label="English",
            format="vtt",
            episode_id=uuid.UUID(ids["episodes"][0]["id"]),
        )

    run_service(settings, setup)

    # A licensed subtitle whose host is not allowlisted and a user upload on an
    # allowlisted host (inserted via another write path) must not be exposed.
    execute_sql(
        settings.database_url,
        "INSERT INTO subtitles (title_id, language, label, format, source_url, source) "
        "VALUES (CAST(:title_id AS uuid), 'de', 'Deutsch', 'vtt', "
        "'https://evil.example/sub.vtt', 'licensed')",
        {"title_id": ids["fight_club"]["id"]},
    )
    execute_sql(
        settings.database_url,
        "INSERT INTO subtitles (title_id, language, label, format, source_url, source) "
        "VALUES (CAST(:title_id AS uuid), 'fr', 'User Host', 'vtt', "
        "'https://subs.fixture.test/user-host.vtt', 'user')",
        {"title_id": ids["fight_club"]["id"]},
    )

    with TestClient(create_app(settings)) as client:
        response = client.get(f"/api/v1/titles/{FIGHT_CLUB_SLUG}/subtitles")
        assert response.status_code == 200, response.text
        assert response.headers["cache-control"] == CACHE_CONTROL
        body = response.json()
        assert body["title_id"] == ids["fight_club"]["id"]
        assert [(i["language"], i["label"], i["source"], i["format"]) for i in body["items"]] == [
            ("en", "English", "licensed", "vtt"),
            ("fa", "فارسی", "provider", "srt"),
        ]
        assert body["items"][0]["episode_id"] is None
        assert body["items"][1]["is_forced"] is False
        assert body["items"][1]["is_sdh"] is True
        for item in body["items"]:
            assert "source_url" not in item

        tv_base = f"/api/v1/titles/{BREAKING_BAD_SLUG}/subtitles"
        title_level = client.get(tv_base)
        assert title_level.status_code == 200, title_level.text
        assert [i["label"] for i in title_level.json()["items"]] == ["English"]
        assert title_level.json()["items"][0]["episode_id"] is None

        episode_one = client.get(tv_base, params={"episode_id": ids["episodes"][0]["id"]})
        assert episode_one.status_code == 200, episode_one.text
        assert [i["episode_id"] for i in episode_one.json()["items"]] == [ids["episodes"][0]["id"]]
        episode_two = client.get(tv_base, params={"episode_id": ids["episodes"][1]["id"]})
        assert episode_two.status_code == 200
        assert episode_two.json()["items"] == []
        _assert_error(
            client.get(tv_base, params={"episode_id": str(uuid.uuid4())}),
            status_code=404,
            code="not_found",
            message="Episode not found.",
        )
        _assert_error(
            client.get(
                f"/api/v1/titles/{FIGHT_CLUB_SLUG}/subtitles",
                params={"episode_id": ids["episodes"][0]["id"]},
            ),
            status_code=404,
            code="not_found",
            message="Episode not found.",
        )
        _assert_error(
            client.get("/api/v1/titles/does-not-exist/subtitles"),
            status_code=404,
            code="not_found",
            message="Title not found.",
        )

    # Default configuration denies every subtitle host until configured.
    with TestClient(create_app(auth_settings)) as default_client:
        response = default_client.get(f"/api/v1/titles/{FIGHT_CLUB_SLUG}/subtitles")
        assert response.status_code == 200, response.text
        assert response.json()["items"] == []


def test_service_invariants_for_providers_sources_and_subtitles(
    auth_settings: Settings,
) -> None:
    settings = auth_settings.model_copy(update={"streaming_allowed_subtitle_hosts": [SUBS_HOST]})
    seed_catalog(settings)
    ids = catalog_ids(settings)
    season_one_id = uuid.UUID(ids["seasons"][0]["id"])
    episode_one_id = uuid.UUID(ids["episodes"][0]["id"])

    async def setup(service: Any, session: Any) -> None:
        fight_club = await _get_title(session, FIGHT_CLUB_SLUG)
        breaking_bad = await _get_title(session, BREAKING_BAD_SLUG)

        for kwargs in (
            {"slug": "Bad_Slug", "name": "Bad"},
            {"slug": "a" * 61, "name": "Bad"},
            {"slug": "ok-slug", "name": "  "},
            {"slug": "ok-slug", "name": "Ok", "integration_type": "embed"},
            {"slug": "ok-slug", "name": "Ok", "logo_url": "javascript:alert(1)"},
            {"slug": "ok-slug", "name": "Ok", "homepage_url": "http://example.test/"},
        ):
            with pytest.raises(ValueError):
                await service.ensure_provider(**kwargs)

        netflix = await service.ensure_provider(slug="netflix", name="Netflix")
        again = await service.ensure_provider(
            slug="netflix",
            name="Netflix Updated",
            watch_party_allowed=False,
        )
        assert again.id == netflix.id
        assert again.name == "Netflix Updated"

        inactive = await service.ensure_provider(
            slug="inactive",
            name="Inactive",
            is_active=False,
        )
        with pytest.raises(ValueError, match="not active"):
            await service.add_source(
                provider=inactive,
                title=fight_club,
                region="US",
                offer_type="flatrate",
                quality="hd",
                deep_link_url=TMDB_HOST_LINK_MOVIE,
            )

        for kwargs in (
            {"region": "USA"},
            {"offer_type": "stream"},
            {"quality": "4k"},
            {"deep_link_url": "http://www.themoviedb.org/movie/550"},
            {"deep_link_url": "javascript:alert(1)"},
            {"deep_link_url": "https://evil.example/movie/550"},
            {
                "available_from": utcnow().date(),
                "available_to": utcnow().date() - timedelta(days=1),
            },
            {"season_id": season_one_id, "episode_id": episode_one_id},
        ):
            call = {
                "provider": netflix,
                "title": fight_club,
                "region": "US",
                "offer_type": "flatrate",
                "quality": "hd",
                "deep_link_url": TMDB_HOST_LINK_MOVIE,
                **kwargs,
            }
            with pytest.raises(ValueError):
                await service.add_source(**call)

        with pytest.raises(ValueError, match="Season does not belong"):
            await service.add_source(
                provider=netflix,
                title=fight_club,
                region="US",
                offer_type="flatrate",
                quality="hd",
                deep_link_url=TMDB_HOST_LINK_MOVIE,
                season_id=season_one_id,
            )
        with pytest.raises(ValueError, match="Season does not belong"):
            await service.add_source(
                provider=netflix,
                title=breaking_bad,
                region="US",
                offer_type="flatrate",
                quality="hd",
                deep_link_url=TMDB_HOST_LINK_TV,
                season_id=uuid.uuid4(),
            )
        with pytest.raises(ValueError, match="Episode does not belong"):
            await service.add_source(
                provider=netflix,
                title=fight_club,
                region="US",
                offer_type="flatrate",
                quality="hd",
                deep_link_url=TMDB_HOST_LINK_MOVIE,
                episode_id=episode_one_id,
            )
        with pytest.raises(ValueError, match="Episode does not belong"):
            await service.add_source(
                provider=netflix,
                title=breaking_bad,
                region="US",
                offer_type="flatrate",
                quality="hd",
                deep_link_url=TMDB_HOST_LINK_TV,
                episode_id=uuid.uuid4(),
            )

        partner = await service.ensure_provider(
            slug="partner",
            name="Partner",
            integration_type="partner_api",
        )
        with pytest.raises(ValueError, match="Partner API providers require"):
            await service.add_source(
                provider=partner,
                title=fight_club,
                region="US",
                offer_type="flatrate",
                quality="hd",
                deep_link_url=TMDB_HOST_LINK_MOVIE,
            )

        manual = await service.ensure_provider(
            slug="manual",
            name="Manual",
            integration_type="manual",
        )
        manual_source = await service.add_source(
            provider=manual,
            title=fight_club,
            region="US",
            offer_type="flatrate",
            quality="hd",
            deep_link_url=TMDB_HOST_LINK_MOVIE,
        )
        assert manual_source.deep_link_url == TMDB_HOST_LINK_MOVIE

        first = await service.add_source(
            provider=netflix,
            title=fight_club,
            region="US",
            offer_type="flatrate",
            quality="hd",
            deep_link_url=TMDB_HOST_LINK_MOVIE,
        )
        second = await service.add_source(
            provider=netflix,
            title=fight_club,
            region="US",
            offer_type="flatrate",
            quality="hd",
            deep_link_url=TMDB_HOST_LINK_MOVIE + "&updated=1",
        )
        assert second.id == first.id
        assert second.deep_link_url == TMDB_HOST_LINK_MOVIE + "&updated=1"
        await session.flush()
        count = (
            await session.execute(
                text(
                    "SELECT COUNT(*) FROM streaming_sources WHERE title_id = CAST(:tid AS uuid) "
                    "AND provider_id = CAST(:pid AS uuid)"
                ),
                {"tid": ids["fight_club"]["id"], "pid": str(netflix.id)},
            )
        ).scalar_one()
        assert count == 1

        # A title deleted between lookups cannot receive new sources.
        fight_club.deleted_at = utcnow()
        with pytest.raises(ValueError, match="deleted title"):
            await service.add_source(
                provider=netflix,
                title=fight_club,
                region="GB",
                offer_type="flatrate",
                quality="hd",
                deep_link_url=TMDB_HOST_LINK_MOVIE,
            )
        fight_club.deleted_at = None

        for kwargs in (
            {"source": "scraped"},
            {"source": "user"},
            {"source": "provider", "format": "ass"},
            {"source": "provider", "language": "english!"},
            {"source": "provider", "language": "en", "label": "  "},
            {
                "source": "provider",
                "source_url": "https://evil.example/sub.vtt",
            },
            {
                "source": "licensed",
                "source_url": "http://subs.fixture.test/sub.vtt",
            },
            {
                "source": "provider",
                "source_url": f"https://{SUBS_HOST}/sub.vtt",
                "episode_id": uuid.uuid4(),
            },
        ):
            call = {
                "title": fight_club,
                "source": "provider",
                "source_url": f"https://{SUBS_HOST}/en.vtt",
                "language": "en",
                "label": "English",
                "format": "vtt",
                **kwargs,
            }
            if call["source"] == "user":
                with pytest.raises(ValueError, match="uploader"):
                    await service.create_subtitle(**call)
                continue
            with pytest.raises(ValueError):
                await service.create_subtitle(**call)

        with pytest.raises(ValueError, match="TV title"):
            await service.create_subtitle(
                title=fight_club,
                source="provider",
                source_url=f"https://{SUBS_HOST}/ep.vtt",
                language="en",
                label="English",
                format="vtt",
                episode_id=episode_one_id,
            )

        first_subtitle = await service.create_subtitle(
            title=breaking_bad,
            source="licensed",
            source_url=f"https://{SUBS_HOST}/bb.vtt",
            language="en",
            label="English",
            format="vtt",
        )
        same_subtitle = await service.create_subtitle(
            title=breaking_bad,
            source="licensed",
            source_url=f"https://{SUBS_HOST}/bb.vtt",
            language="en",
            label="English",
            format="vtt",
            is_forced=True,
        )
        assert same_subtitle.id == first_subtitle.id
        assert same_subtitle.is_forced is True
        stored = (
            await session.execute(select(Subtitle).where(Subtitle.id == first_subtitle.id))
        ).scalar_one()
        assert stored.is_forced is True

    run_service(settings, setup)


def test_database_constraints_reject_invalid_streaming_rows(
    auth_settings: Settings,
) -> None:
    seed_catalog(auth_settings)
    ids = catalog_ids(auth_settings)
    season_one_id = ids["seasons"][0]["id"]
    episode_one_id = ids["episodes"][0]["id"]
    provider_id: str | None = None

    async def setup(service: Any, session: Any) -> None:
        nonlocal provider_id
        provider = await service.ensure_provider(slug="netflix", name="Netflix")
        provider_id = str(provider.id)

    run_service(auth_settings, setup)
    assert provider_id is not None
    pid = provider_id
    movie_id = ids["fight_club"]["id"]

    insert_sql = (
        "INSERT INTO streaming_sources (provider_id, title_id, season_id, episode_id, "
        "region, offer_type, quality, deep_link_url, available_from, available_to) "
        "VALUES (CAST(:provider_id AS uuid), CAST(:title_id AS uuid), "
        "CAST(:season_id AS uuid), CAST(:episode_id AS uuid), :region, :offer_type, "
        ":quality, :deep_link_url, :available_from, :available_to)"
    )

    def params_for(**overrides: Any) -> dict[str, Any]:
        values: dict[str, Any] = {
            "provider_id": pid,
            "title_id": movie_id,
            "season_id": None,
            "episode_id": None,
            "region": "US",
            "offer_type": "flatrate",
            "quality": "hd",
            "deep_link_url": TMDB_HOST_LINK_MOVIE,
            "available_from": None,
            "available_to": None,
            **overrides,
        }
        return values

    for overrides in (
        {"region": "us"},
        {"offer_type": "stream"},
        {"quality": "4k"},
        {"season_id": season_one_id, "episode_id": episode_one_id},
        {"available_from": date(2026, 1, 2), "available_to": date(2026, 1, 1)},
    ):
        with pytest.raises(IntegrityError):
            execute_sql(auth_settings.database_url, insert_sql, params_for(**overrides))

    valid = params_for()
    execute_sql(auth_settings.database_url, insert_sql, valid)
    # NULLS NOT DISTINCT makes a matching second title-level row collide.
    with pytest.raises(IntegrityError):
        execute_sql(auth_settings.database_url, insert_sql, valid)

    with pytest.raises(IntegrityError):
        execute_sql(
            auth_settings.database_url,
            "INSERT INTO subtitles (title_id, language, label, format, source_url, source) "
            "VALUES (CAST(:title_id AS uuid), 'en', 'English', 'ass', "
            "'https://subs.fixture.test/a.ass', 'licensed')",
            {"title_id": movie_id},
        )
    with pytest.raises(IntegrityError):
        execute_sql(
            auth_settings.database_url,
            "INSERT INTO subtitles (title_id, language, label, format, source_url, source) "
            "VALUES (CAST(:title_id AS uuid), 'en', 'English', 'vtt', "
            "'https://subs.fixture.test/a.vtt', 'scraped')",
            {"title_id": movie_id},
        )
    with pytest.raises(IntegrityError):
        execute_sql(
            auth_settings.database_url,
            "INSERT INTO streaming_providers (slug, name, integration_type) "
            "VALUES ('bad-provider', 'Bad', 'embed')",
        )


def test_sources_and_subtitles_cascade_with_title_and_restrict_provider_deletion(
    auth_settings: Settings,
) -> None:
    settings = auth_settings.model_copy(update={"streaming_allowed_subtitle_hosts": [SUBS_HOST]})
    seed_catalog(settings)

    async def setup(service: Any, session: Any) -> None:
        fight_club = await _get_title(session, FIGHT_CLUB_SLUG)
        netflix = await service.ensure_provider(slug="netflix", name="Netflix")
        await service.add_source(
            provider=netflix,
            title=fight_club,
            region="US",
            offer_type="flatrate",
            quality="hd",
            deep_link_url=TMDB_HOST_LINK_MOVIE,
        )
        await service.create_subtitle(
            title=fight_club,
            source="licensed",
            source_url=f"https://{SUBS_HOST}/fight-club/en.vtt",
            language="en",
            label="English",
            format="vtt",
        )

    run_service(settings, setup)
    provider_id = _provider_ids(settings)["netflix"]

    with pytest.raises(IntegrityError):
        execute_sql(
            settings.database_url,
            "DELETE FROM streaming_providers WHERE id = CAST(:pid AS uuid)",
            {"pid": provider_id},
        )
    execute_sql(
        settings.database_url,
        "DELETE FROM titles WHERE slug = :slug",
        {"slug": FIGHT_CLUB_SLUG},
    )
    assert fetch_all(settings.database_url, "SELECT id FROM streaming_sources") == []
    assert fetch_all(settings.database_url, "SELECT id FROM subtitles") == []
    assert fetch_all(settings.database_url, "SELECT id FROM streaming_providers")
