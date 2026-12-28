from __future__ import annotations

import asyncio
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from app import cli
from app.core.config import Settings
from app.db.engine import create_database_engine
from app.db.session import create_session_factory
from app.integrations.provider import ProviderRequestError
from app.modules.streaming.sync import run_availability_sync
from tests.integration.helpers import fetch_all, run_async
from tests.integration.streaming_helpers import (
    TMDB_HOST_LINK_MOVIE,
    TMDB_HOST_LINK_MOVIE_IR,
    TMDB_HOST_LINK_TV,
    FakeAvailabilityProvider,
    offer,
    run_availability,
    run_service,
    seed_catalog,
)

pytestmark = pytest.mark.integration


def test_availability_sync_is_idempotent_deactivates_stale_and_preserves_policy(
    auth_settings: Settings,
) -> None:
    seed_catalog(auth_settings)
    provider = FakeAvailabilityProvider()
    provider.set_offers(
        "movie",
        "550",
        [
            offer(
                "Netflix",
                provider_external_id="8",
                region="US",
                offer_type="flatrate",
                deep_link_url=TMDB_HOST_LINK_MOVIE,
            ),
            offer(
                "Amazon Prime Video",
                provider_external_id="9",
                region="US",
                offer_type="rent",
                deep_link_url=TMDB_HOST_LINK_MOVIE,
                provider_logo_url=None,
            ),
            offer(
                "Netflix",
                provider_external_id="8",
                region="IR",
                offer_type="flatrate",
                deep_link_url=TMDB_HOST_LINK_MOVIE_IR,
            ),
            offer(
                "Evil Scraper",
                provider_external_id="666",
                region="US",
                offer_type="flatrate",
                deep_link_url="https://evil.example/movie/550",
            ),
        ],
    )

    first = run_availability(auth_settings, provider, ["US", "IR"])

    assert first["status"] == "partial"
    assert first["regions"] == ["US", "IR"]
    assert first["items_processed"] == 2
    assert first["items_created"] == 3
    assert first["items_updated"] == 0
    assert first["items_skipped"] == 1
    assert first["items_deactivated"] == 0
    assert first["items_failed"] == 0
    assert first["error_summary"] is not None
    assert "rejected unvalidated deep link" in first["error_summary"]

    providers = {
        row["slug"]: row
        for row in fetch_all(
            auth_settings.database_url,
            "SELECT id, slug, name, logo_url, integration_type, watch_party_allowed, "
            "is_active FROM streaming_providers",
        )
    }
    assert set(providers) == {"netflix", "amazon-prime-video"}
    assert providers["netflix"]["integration_type"] == "deep_link"
    assert providers["netflix"]["watch_party_allowed"] is False
    assert providers["netflix"]["is_active"] is True
    assert providers["netflix"]["logo_url"] == "https://image.tmdb.org/t/p/w92/netflix.jpg"
    assert providers["amazon-prime-video"]["logo_url"] is None

    sources = fetch_all(
        auth_settings.database_url,
        "SELECT s.id, p.slug, s.region, s.offer_type, s.quality, s.deep_link_url, "
        "s.season_id, s.episode_id, s.is_active, s.last_verified_at "
        "FROM streaming_sources s JOIN streaming_providers p ON p.id = s.provider_id "
        "ORDER BY p.slug, s.region",
    )
    assert [(row["slug"], row["region"], row["offer_type"]) for row in sources] == [
        ("amazon-prime-video", "US", "rent"),
        ("netflix", "IR", "flatrate"),
        ("netflix", "US", "flatrate"),
    ]
    assert all(row["quality"] == "unknown" for row in sources)
    assert all(row["season_id"] is None and row["episode_id"] is None for row in sources)
    assert all(row["is_active"] is True for row in sources)
    assert all(row["last_verified_at"] is not None for row in sources)
    netflix_source_id = next(
        row["id"] for row in sources if row["slug"] == "netflix" and row["region"] == "US"
    )

    # Operators may enable the policy flag on an existing provider row; the
    # next metadata sync must preserve it and preserve provider identity.
    run_service(
        auth_settings,
        lambda service, session: service.ensure_provider(
            slug="netflix",
            name="Netflix",
            integration_type="deep_link",
            logo_url="https://image.tmdb.org/t/p/w92/netflix.jpg",
            watch_party_allowed=True,
            is_active=True,
        ),
    )

    provider2 = FakeAvailabilityProvider()
    updated_us_link = "https://www.themoviedb.org/movie/550/watch?locale=US&fresh=1"
    provider2.set_offers(
        "movie",
        "550",
        [
            offer("Netflix", region="US", deep_link_url=updated_us_link),
            offer("Netflix", region="IR", deep_link_url=TMDB_HOST_LINK_MOVIE_IR),
        ],
    )
    second = run_availability(auth_settings, provider2, ["US", "IR"])

    assert second["status"] == "succeeded"
    assert second["items_processed"] == 2
    assert second["items_created"] == 0
    assert second["items_updated"] == 2
    assert second["items_skipped"] == 0
    # Amazon US is no longer offered and is deactivated along with the rows
    # refreshed for Netflix below.
    assert second["items_deactivated"] == 3
    assert second["items_failed"] == 0
    assert second["error_summary"] is None

    netflix = fetch_all(
        auth_settings.database_url,
        "SELECT watch_party_allowed, integration_type, is_active FROM streaming_providers "
        "WHERE slug = 'netflix'",
    )
    assert netflix == [
        {"watch_party_allowed": True, "integration_type": "deep_link", "is_active": True}
    ]
    active_sources = fetch_all(
        auth_settings.database_url,
        "SELECT s.id, p.slug, s.region, s.deep_link_url FROM streaming_sources s "
        "JOIN streaming_providers p ON p.id = s.provider_id WHERE s.is_active "
        "ORDER BY p.slug, s.region",
    )
    assert [(row["slug"], row["region"]) for row in active_sources] == [
        ("netflix", "IR"),
        ("netflix", "US"),
    ]
    netflix_us = active_sources[1]
    assert netflix_us["id"] == netflix_source_id
    assert netflix_us["deep_link_url"] == updated_us_link
    total_sources = fetch_all(
        auth_settings.database_url,
        "SELECT COUNT(*) AS count FROM streaming_sources",
    )
    assert total_sources[0]["count"] == 3

    # Availability disappearing for a title+region deactivates stale sources.
    provider3 = FakeAvailabilityProvider()
    third = run_availability(auth_settings, provider3, ["US", "IR"])

    assert third["status"] == "succeeded"
    assert third["items_created"] == 0
    assert third["items_updated"] == 0
    assert third["items_deactivated"] == 2
    still_active = fetch_all(
        auth_settings.database_url,
        "SELECT COUNT(*) AS count FROM streaming_sources WHERE is_active",
    )
    assert still_active[0]["count"] == 0
    assert len(provider2.calls) == 2
    assert len(provider3.calls) == 2


def test_availability_sync_skips_inactive_and_non_deep_link_providers(
    auth_settings: Settings,
) -> None:
    seed_catalog(auth_settings)

    async def setup(service: Any, session: Any) -> None:
        await service.ensure_provider(
            slug="fixture-partner",
            name="Fixture Partner",
            integration_type="partner_api",
            watch_party_allowed=True,
        )
        await service.ensure_provider(
            slug="inactive-provider",
            name="Inactive Provider",
            integration_type="deep_link",
            is_active=False,
        )

    run_service(auth_settings, setup)
    provider = FakeAvailabilityProvider()
    provider.set_offers(
        "movie",
        "550",
        [
            offer(
                "Fixture Partner", provider_external_id="101", deep_link_url=TMDB_HOST_LINK_MOVIE
            ),
            offer(
                "Inactive Provider", provider_external_id="102", deep_link_url=TMDB_HOST_LINK_MOVIE
            ),
            offer("Fixture Live", provider_external_id="103", deep_link_url=TMDB_HOST_LINK_MOVIE),
        ],
    )

    result = run_availability(auth_settings, provider, ["US"])

    assert result["status"] == "succeeded"
    assert result["items_processed"] == 2
    assert result["items_created"] == 1
    assert result["items_skipped"] == 2
    assert result["error_summary"] is None

    providers = {
        row["slug"]: row
        for row in fetch_all(
            auth_settings.database_url,
            "SELECT slug, integration_type, watch_party_allowed, is_active "
            "FROM streaming_providers",
        )
    }
    assert providers["fixture-partner"] == {
        "slug": "fixture-partner",
        "integration_type": "partner_api",
        "watch_party_allowed": True,
        "is_active": True,
    }
    assert providers["inactive-provider"]["is_active"] is False
    assert providers["fixture-live"] == {
        "slug": "fixture-live",
        "integration_type": "deep_link",
        "watch_party_allowed": False,
        "is_active": True,
    }
    sources = fetch_all(
        auth_settings.database_url,
        "SELECT p.slug, s.is_active FROM streaming_sources s "
        "JOIN streaming_providers p ON p.id = s.provider_id",
    )
    assert sources == [{"slug": "fixture-live", "is_active": True}]


def test_availability_sync_not_configured_returns_message_and_stores_nothing(
    auth_settings: Settings,
) -> None:
    seed_catalog(auth_settings)
    provider = FakeAvailabilityProvider(configured=False)

    result = run_availability(auth_settings, provider, ["US"])

    assert result["status"] == "not_configured"
    assert "TMDB_API_KEY" in result["message"]
    assert result["items_processed"] == 0
    assert result["items_created"] == 0
    assert result["error_summary"] is None
    assert provider.calls == []
    assert fetch_all(auth_settings.database_url, "SELECT id FROM streaming_providers") == []
    assert fetch_all(auth_settings.database_url, "SELECT id FROM streaming_sources") == []


def test_availability_sync_failure_isolated_per_title(
    auth_settings: Settings,
) -> None:
    seed_catalog(auth_settings)
    provider = FakeAvailabilityProvider()
    provider.fail("movie", "550", ProviderRequestError("TMDB request timed out."))
    provider.set_offers(
        "tv_show",
        "1399",
        [offer("Netflix", region="US", deep_link_url=TMDB_HOST_LINK_TV)],
    )

    result = run_availability(auth_settings, provider, ["US"])

    assert result["status"] == "partial"
    assert result["items_processed"] == 2
    assert result["items_failed"] == 1
    assert result["items_created"] == 1
    assert result["error_summary"] is not None
    assert "request_failed" in result["error_summary"]
    assert "TMDB_API_KEY" not in result["error_summary"]
    sources = fetch_all(
        auth_settings.database_url,
        "SELECT t.slug AS title_slug, s.is_active FROM streaming_sources s "
        "JOIN titles t ON t.id = s.title_id",
    )
    assert sources == [{"title_slug": "breaking-bad-tv-1399", "is_active": True}]


def test_availability_sync_rejects_invalid_regions(auth_settings: Settings) -> None:
    provider = FakeAvailabilityProvider()

    with pytest.raises(ValueError, match="ISO 3166-1"):
        run_availability(auth_settings, provider, ["USA"])
    with pytest.raises(ValueError, match="at least one region"):
        run_availability(auth_settings, provider, [])
    assert provider.calls == []


def test_sync_availability_cli_without_tmdb_key_reports_not_configured(
    auth_settings: Settings,
    capsys: pytest.CaptureFixture[str],
) -> None:
    unconfigured = auth_settings.model_copy(update={"tmdb_api_key": None})

    exit_code = asyncio.run(cli.run(["sync-availability"], settings=unconfigured))
    output = capsys.readouterr()

    assert exit_code == 1
    assert "not configured" in output.err
    assert "TMDB_API_KEY" in output.err
    assert output.out == ""
    assert fetch_all(auth_settings.database_url, "SELECT id FROM streaming_providers") == []
    assert fetch_all(auth_settings.database_url, "SELECT id FROM streaming_sources") == []


def test_sync_availability_cli_passes_regions_and_reports_summary(
    auth_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    captured: dict[str, Any] = {}

    async def fake_run(
        session: Any,
        settings: Settings,
        *,
        provider: Any = None,
        regions: Any = None,
    ) -> dict[str, Any]:
        captured["regions"] = list(regions) if regions is not None else None
        return {
            "status": "succeeded",
            "items_processed": 2,
            "items_created": 1,
            "items_updated": 1,
            "items_skipped": 0,
            "items_deactivated": 0,
            "items_failed": 0,
            "error_summary": None,
        }

    monkeypatch.setattr(cli, "run_availability_sync", fake_run)

    exit_code = asyncio.run(
        cli.run(["sync-availability", "--regions", "us,ir"], settings=auth_settings)
    )
    output = capsys.readouterr()

    assert exit_code == 0
    assert captured["regions"] == ["us", "ir"]
    assert (
        output.out.strip() == "Availability sync succeeded: processed=2 created=1 updated=1 "
        "skipped=0 deactivated=0 failed=0"
    )
    assert output.err == ""

    async def partial_run(
        session: Any,
        settings: Settings,
        *,
        provider: Any = None,
        regions: Any = None,
    ) -> dict[str, Any]:
        return {
            "status": "partial",
            "items_processed": 1,
            "items_created": 0,
            "items_updated": 0,
            "items_skipped": 1,
            "items_deactivated": 0,
            "items_failed": 0,
            "error_summary": "title:1 rejected unvalidated deep link",
        }

    monkeypatch.setattr(cli, "run_availability_sync", partial_run)
    exit_code = asyncio.run(cli.run(["sync-availability"], settings=auth_settings))
    output = capsys.readouterr()

    assert exit_code == 1
    assert "Availability sync partial" in output.out
    assert "Errors: title:1 rejected unvalidated deep link" in output.err


def test_run_availability_sync_accepts_regions_override(auth_settings: Settings) -> None:
    seed_catalog(auth_settings)
    provider = FakeAvailabilityProvider()
    provider.set_offers(
        "movie",
        "550",
        [offer("Netflix", region="IR", deep_link_url=TMDB_HOST_LINK_MOVIE_IR)],
    )

    result = run_availability(auth_settings, provider, ["IR"])
    assert result["status"] == "succeeded"
    assert result["regions"] == ["IR"]
    assert provider.calls and provider.calls[0][2] == ("IR",)
    sources = fetch_all(
        auth_settings.database_url,
        "SELECT region FROM streaming_sources WHERE is_active",
    )
    assert sources == [{"region": "IR"}]


def test_run_availability_sync_with_unconfigured_tmdb_settings(
    auth_settings: Settings,
) -> None:
    unconfigured = auth_settings.model_copy(update={"tmdb_api_key": None})

    async def run() -> dict[str, Any]:
        engine = create_database_engine(unconfigured)
        factory: async_sessionmaker[Any] = create_session_factory(engine)
        try:
            async with factory() as session:
                return await run_availability_sync(session, unconfigured)
        finally:
            await engine.dispose()

    result = run_async(run())

    assert result["status"] == "not_configured"
    assert "TMDB_API_KEY" in result["message"]
    assert result["items_processed"] == 0
    assert fetch_all(auth_settings.database_url, "SELECT id FROM streaming_providers") == []
