from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.integrations.streaming import (
    PartnerAdapterRegistry,
    PartnerPlaybackSession,
    PlaybackNotAllowedError,
    get_default_partner_registry,
)
from app.modules.streaming.links import allowed_https_url, https_url
from app.modules.streaming.policy import (
    create_partner_playback_session,
    resolve_playback_policy,
)
from app.worker import tasks as worker_tasks
from app.worker.tasks import sync_streaming_availability

# --- Deep-link / URL validation -------------------------------------------


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://www.themoviedb.org/movie/550", "https://www.themoviedb.org/movie/550"),
        ("https://WWW.THEMOVIEDB.ORG/tv/1399", "https://WWW.THEMOVIEDB.ORG/tv/1399"),
        (
            "https://www.themoviedb.org/movie/550/watch?locale=US",
            "https://www.themoviedb.org/movie/550/watch?locale=US",
        ),
        ("https://www.themoviedb.org:443/movie/550", "https://www.themoviedb.org:443/movie/550"),
    ],
)
def test_allowed_https_url_accepts_clean_allowlisted_https(url: str, expected: str) -> None:
    assert allowed_https_url(url, ["www.themoviedb.org"]) == expected


@pytest.mark.parametrize(
    "url",
    [
        "http://www.themoviedb.org/movie/550",
        "javascript:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "https://evil.example/movie/550",
        "https://www.themoviedb.org.evil.example/movie/550",
        "https://user:pass@www.themoviedb.org/movie/550",
        "https://www.themoviedb.org/movie/550#frag",
        "https://www.themoviedb.org:8443/movie/550",
        "https://www.themoviedb.org/movie/550\nX-Injected: 1",
        " https://www.themoviedb.org/movie/550 extra",
        "https://www.themoviedb.org",
        "",
        None,
        123,
        "https://www.themoviedb.org/" + "a" * 3000,
    ],
)
def test_allowed_https_url_rejects_unsafe_or_unlisted_urls(url: object) -> None:
    assert allowed_https_url(url, ["www.themoviedb.org"]) is None


def test_allowed_https_url_defaults_to_deny_without_allowlist() -> None:
    assert allowed_https_url("https://www.themoviedb.org/movie/550", []) is None
    assert allowed_https_url("https://www.themoviedb.org/movie/550", [" "]) is None


def test_allowed_https_url_normalizes_host_allowlist_entries() -> None:
    assert (
        allowed_https_url(
            "https://cdn.example.test/sub.vtt",
            [" CDN.Example.Test. "],
        )
        == "https://cdn.example.test/sub.vtt"
    )


def test_https_url_accepts_clean_https_without_host_allowlist() -> None:
    assert https_url("https://cdn.example.test/logo.png") == "https://cdn.example.test/logo.png"
    assert https_url("http://cdn.example.test/logo.png") is None
    assert https_url("javascript:alert(1)") is None
    assert https_url("https://user:pass@cdn.example.test/logo.png") is None
    assert https_url("https://cdn.example.test/logo.png#x") is None
    assert https_url("https://cdn.example.test:8080/logo.png") is None


# --- Streaming settings ----------------------------------------------------


def test_streaming_settings_defaults_are_deny_by_default(
    valid_settings_kwargs: dict[str, Any],
) -> None:
    settings = Settings(**valid_settings_kwargs)

    assert settings.streaming_regions == ["US"]
    assert settings.default_streaming_region == "US"
    assert settings.streaming_allowed_deep_link_hosts == ["www.themoviedb.org"]
    assert settings.streaming_allowed_subtitle_hosts == []
    assert settings.streaming_watch_party_allowed_slugs == []


def test_streaming_settings_parse_and_normalize_lists(
    valid_settings_kwargs: dict[str, Any],
) -> None:
    settings = Settings(
        **{
            **valid_settings_kwargs,
            "streaming_regions": "us, ir ,US,ca",
            "streaming_allowed_deep_link_hosts": "WWW.THEMOVIEDB.ORG., watch.fixture.test",
            "streaming_allowed_subtitle_hosts": "CDN.Fixture.Test",
            "streaming_watch_party_allowed_slugs": "Fixture-Partner, other-partner",
        }
    )

    assert settings.streaming_regions == ["US", "IR", "CA"]
    assert settings.default_streaming_region == "US"
    assert settings.streaming_allowed_deep_link_hosts == [
        "www.themoviedb.org",
        "watch.fixture.test",
    ]
    assert settings.streaming_allowed_subtitle_hosts == ["cdn.fixture.test"]
    assert settings.streaming_watch_party_allowed_slugs == [
        "fixture-partner",
        "other-partner",
    ]


def test_streaming_settings_load_from_environment(
    monkeypatch: pytest.MonkeyPatch,
    valid_settings_kwargs: dict[str, Any],
) -> None:
    monkeypatch.setenv("STREAMING_REGIONS", "gb,de")
    monkeypatch.setenv("STREAMING_ALLOWED_DEEP_LINK_HOSTS", "watch.fixture.test")
    monkeypatch.setenv("STREAMING_ALLOWED_SUBTITLE_HOSTS", "subs.fixture.test")
    monkeypatch.setenv("STREAMING_WATCH_PARTY_ALLOWED_SLUGS", "fixture-partner")

    settings = Settings(**valid_settings_kwargs)

    assert settings.streaming_regions == ["GB", "DE"]
    assert settings.streaming_allowed_deep_link_hosts == ["watch.fixture.test"]
    assert settings.streaming_allowed_subtitle_hosts == ["subs.fixture.test"]
    assert settings.streaming_watch_party_allowed_slugs == ["fixture-partner"]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("streaming_regions", []),
        ("streaming_regions", ["USA"]),
        ("streaming_regions", ["12"]),
        ("streaming_allowed_deep_link_hosts", ["https://www.themoviedb.org"]),
        ("streaming_allowed_deep_link_hosts", ["*.themoviedb.org"]),
        ("streaming_allowed_subtitle_hosts", ["bad host"]),
        ("streaming_watch_party_allowed_slugs", ["Not_A_Slug"]),
        ("streaming_watch_party_allowed_slugs", [""]),
    ],
)
def test_streaming_settings_reject_invalid_values(
    valid_settings_kwargs: dict[str, Any],
    field: str,
    value: Any,
) -> None:
    with pytest.raises(ValidationError):
        Settings(**{**valid_settings_kwargs, field: value})


# --- Playback policy -------------------------------------------------------


def test_deep_link_policy_requires_valid_link_and_never_embeds(
    unit_settings: Settings,
) -> None:
    registry = PartnerAdapterRegistry()

    playable = resolve_playback_policy(
        provider_slug="fixture-provider",
        integration_type="deep_link",
        provider_watch_party_allowed=False,
        has_valid_deep_link=True,
        settings=unit_settings,
        registry=registry,
    )
    assert playable.mode == "deep_link"
    assert playable.playable is True
    assert playable.embed_allowed is False
    assert playable.watch_party_allowed is False
    assert playable.session_required is False

    unplayable = resolve_playback_policy(
        provider_slug="fixture-provider",
        integration_type="deep_link",
        provider_watch_party_allowed=True,
        has_valid_deep_link=False,
        settings=unit_settings,
        registry=registry,
    )
    assert unplayable.playable is False
    assert unplayable.embed_allowed is False


@pytest.mark.parametrize(
    ("db_flag", "settings_slugs", "expected"),
    [
        (False, [], False),
        (True, [], False),
        (False, ["fixture-provider"], False),
        (True, ["fixture-provider"], True),
        (True, ["some-other-provider"], False),
    ],
)
def test_watch_party_requires_both_db_flag_and_settings_allowlist(
    valid_settings_kwargs: dict[str, Any],
    db_flag: bool,
    settings_slugs: list[str],
    expected: bool,
) -> None:
    settings = Settings(
        **{**valid_settings_kwargs, "streaming_watch_party_allowed_slugs": settings_slugs}
    )
    policy = resolve_playback_policy(
        provider_slug="fixture-provider",
        integration_type="deep_link",
        provider_watch_party_allowed=db_flag,
        has_valid_deep_link=True,
        settings=settings,
        registry=PartnerAdapterRegistry(),
    )
    assert policy.watch_party_allowed is expected


def test_manual_policy_never_embeds_and_defaults_to_deny(
    unit_settings: Settings,
) -> None:
    policy = resolve_playback_policy(
        provider_slug="manual-provider",
        integration_type="manual",
        provider_watch_party_allowed=True,
        has_valid_deep_link=True,
        settings=unit_settings,
        registry=PartnerAdapterRegistry(),
    )
    assert policy.mode == "manual"
    assert policy.playable is True
    assert policy.embed_allowed is False
    assert policy.watch_party_allowed is False


def test_partner_api_is_disabled_without_registered_configured_adapter(
    valid_settings_kwargs: dict[str, Any],
) -> None:
    settings = Settings(
        **{
            **valid_settings_kwargs,
            "streaming_watch_party_allowed_slugs": ["fixture-partner"],
        }
    )
    registry = PartnerAdapterRegistry()

    policy = resolve_playback_policy(
        provider_slug="fixture-partner",
        integration_type="partner_api",
        provider_watch_party_allowed=True,
        has_valid_deep_link=False,
        settings=settings,
        registry=registry,
    )
    assert policy.mode == "partner_api"
    assert policy.playable is False
    assert policy.embed_allowed is False
    assert policy.watch_party_allowed is False
    assert policy.session_required is False

    with pytest.raises(PlaybackNotAllowedError):
        create_partner_playback_session(
            provider_slug="fixture-partner",
            integration_type="partner_api",
            settings=settings,
            registry=registry,
            title_id="title",
            source_id="source",
            user_id="user",
        )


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
        self.session_calls: list[dict[str, object]] = []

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
        call = {
            "title_id": title_id,
            "source_id": source_id,
            "user_id": user_id,
        }
        self.session_calls.append(call)
        return PartnerPlaybackSession(
            provider_slug=self.slug,
            session_token="fixture-session-token",
            expires_at=datetime(2030, 1, 1, tzinfo=UTC),
        )


def test_partner_adapter_registry_normalizes_slugs_and_clears() -> None:
    registry = PartnerAdapterRegistry()
    adapter = _FakePartnerAdapter()
    registry.register(adapter)
    assert registry.get("FIXTURE-PARTNER") is adapter
    assert registry.get(" Fixture-Partner ") is adapter
    assert registry.get("missing") is None
    registry.clear()
    assert registry.get("fixture-partner") is None
    with pytest.raises(ValueError):
        registry.register(_FakePartnerAdapterBlankSlug())


class _FakePartnerAdapterBlankSlug(_FakePartnerAdapter):
    slug = "  "


def test_partner_api_policy_and_session_with_configured_adapter(
    valid_settings_kwargs: dict[str, Any],
) -> None:
    settings = Settings(
        **{
            **valid_settings_kwargs,
            "streaming_watch_party_allowed_slugs": ["fixture-partner"],
        }
    )
    adapter = _FakePartnerAdapter()
    registry = PartnerAdapterRegistry()
    registry.register(adapter)

    policy = resolve_playback_policy(
        provider_slug="fixture-partner",
        integration_type="partner_api",
        provider_watch_party_allowed=True,
        has_valid_deep_link=False,
        settings=settings,
        registry=registry,
    )
    assert policy.playable is True
    assert policy.embed_allowed is True
    assert policy.watch_party_allowed is True
    assert policy.session_required is True

    session = create_partner_playback_session(
        provider_slug="fixture-partner",
        integration_type="partner_api",
        settings=settings,
        registry=registry,
        title_id="title-1",
        source_id="source-1",
        user_id="user-1",
    )
    assert session.provider_slug == "fixture-partner"
    assert adapter.session_calls == [
        {"title_id": "title-1", "source_id": "source-1", "user_id": "user-1"}
    ]


def test_partner_api_watch_party_stays_denied_unless_every_flag_allows(
    valid_settings_kwargs: dict[str, Any],
) -> None:
    allowlisted = Settings(
        **{
            **valid_settings_kwargs,
            "streaming_watch_party_allowed_slugs": ["fixture-partner"],
        }
    )
    no_allowlist = Settings(**valid_settings_kwargs)

    # Adapter allows watch party, DB opts in, but settings allowlist omits slug.
    adapter = _FakePartnerAdapter()
    registry = PartnerAdapterRegistry()
    registry.register(adapter)
    policy = resolve_playback_policy(
        provider_slug="fixture-partner",
        integration_type="partner_api",
        provider_watch_party_allowed=True,
        has_valid_deep_link=False,
        settings=no_allowlist,
        registry=registry,
    )
    assert policy.watch_party_allowed is False

    # Settings + adapter allow, but DB row does not opt in.
    policy = resolve_playback_policy(
        provider_slug="fixture-partner",
        integration_type="partner_api",
        provider_watch_party_allowed=False,
        has_valid_deep_link=False,
        settings=allowlisted,
        registry=registry,
    )
    assert policy.watch_party_allowed is False

    # Settings + DB allow, but adapter does not permit watch party.
    policy = resolve_playback_policy(
        provider_slug="fixture-partner",
        integration_type="partner_api",
        provider_watch_party_allowed=True,
        has_valid_deep_link=False,
        settings=allowlisted,
        registry=registry,
    )
    assert policy.playable is True
    assert policy.watch_party_allowed is True

    disabled_adapter = _FakePartnerAdapter(watch_party_enabled=False)
    registry = PartnerAdapterRegistry()
    registry.register(disabled_adapter)
    policy = resolve_playback_policy(
        provider_slug="fixture-partner",
        integration_type="partner_api",
        provider_watch_party_allowed=True,
        has_valid_deep_link=False,
        settings=allowlisted,
        registry=registry,
    )
    assert policy.watch_party_allowed is False


def test_partner_api_with_unconfigured_or_non_partner_adapter_fails_closed(
    valid_settings_kwargs: dict[str, Any],
) -> None:
    settings = Settings(
        **{
            **valid_settings_kwargs,
            "streaming_watch_party_allowed_slugs": ["fixture-partner"],
        }
    )
    registry = PartnerAdapterRegistry()
    registry.register(_FakePartnerAdapter(configured=False))

    policy = resolve_playback_policy(
        provider_slug="fixture-partner",
        integration_type="partner_api",
        provider_watch_party_allowed=True,
        has_valid_deep_link=False,
        settings=settings,
        registry=registry,
    )
    assert policy.playable is False
    assert policy.embed_allowed is False
    assert policy.watch_party_allowed is False
    assert policy.session_required is False

    # A deep_link provider cannot borrow a registered partner adapter.
    deep_link_policy = resolve_playback_policy(
        provider_slug="fixture-partner",
        integration_type="deep_link",
        provider_watch_party_allowed=True,
        has_valid_deep_link=True,
        settings=settings,
        registry=registry,
    )
    assert deep_link_policy.embed_allowed is False
    assert deep_link_policy.session_required is False

    with pytest.raises(PlaybackNotAllowedError):
        create_partner_playback_session(
            provider_slug="fixture-partner",
            integration_type="deep_link",
            settings=settings,
            registry=registry,
            title_id="t",
            source_id="s",
            user_id="u",
        )


def test_unknown_integration_type_and_default_registry_fail_closed(
    unit_settings: Settings,
) -> None:
    assert get_default_partner_registry().get("fixture-partner") is None
    assert get_default_partner_registry() is get_default_partner_registry()

    policy = resolve_playback_policy(
        provider_slug="fixture-provider",
        integration_type="scrape_streams",
        provider_watch_party_allowed=True,
        has_valid_deep_link=True,
        settings=unit_settings,
        registry=PartnerAdapterRegistry(),
    )
    assert policy.playable is False
    assert policy.embed_allowed is False
    assert policy.watch_party_allowed is False
    assert policy.session_required is False


# --- Worker task -----------------------------------------------------------


def test_sync_streaming_availability_rejects_invalid_regions() -> None:
    with pytest.raises(ValueError, match="list of strings"):
        sync_streaming_availability.run(["US", 12])  # type: ignore[list-item]


def test_sync_streaming_availability_dispatches_regions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    async def fake_run(settings: Settings, regions: list[str] | None) -> dict[str, object]:
        captured["regions"] = regions
        return {"status": "succeeded", "regions": regions}

    monkeypatch.setattr(worker_tasks, "_run_availability_sync", fake_run)
    result = sync_streaming_availability.run(["US", "IR"])

    assert result == {"status": "succeeded", "regions": ["US", "IR"]}
    assert captured["regions"] == ["US", "IR"]
