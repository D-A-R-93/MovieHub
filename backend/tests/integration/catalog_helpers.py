from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from app.integrations.provider import (
    ListName,
    MediaType,
    ProviderCredit,
    ProviderEpisode,
    ProviderGenre,
    ProviderListPage,
    ProviderSeason,
    ProviderSeasonRef,
    ProviderTextTranslation,
    ProviderTitle,
    ProviderTitleRef,
    ProviderTitleTranslation,
    ProviderVideo,
)

PERSON_NORTON = "1"
PERSON_PITT = "2"
PERSON_CRANSTON = "3"
PERSON_FINCHER = "4"
PERSON_GILLIGAN = "5"


class FakeCatalogProvider:
    name = "tmdb"

    def __init__(self, *, configured: bool = True) -> None:
        self.configured = configured
        self.list_pages: dict[tuple[MediaType, ListName, int], ProviderListPage] = {}
        self.titles: dict[tuple[MediaType, str], ProviderTitle] = {}
        self.seasons: dict[tuple[str, int], ProviderSeason] = {}
        self.fail_lists: dict[tuple[MediaType, ListName, int], Exception] = {}
        self.fail_titles: dict[tuple[MediaType, str], Exception] = {}
        self.fail_seasons: dict[tuple[str, int], Exception] = {}
        self.list_calls: list[tuple[MediaType, ListName, int]] = []
        self.title_calls: list[tuple[MediaType, str]] = []
        self.season_calls: list[tuple[str, int]] = []

    def set_list(
        self,
        media_type: MediaType,
        list_name: ListName,
        external_ids: list[str],
        *,
        page: int = 1,
        total_pages: int = 1,
    ) -> None:
        self.list_pages[(media_type, list_name, page)] = ProviderListPage(
            items=tuple(
                ProviderTitleRef(media_type=media_type, external_id=external_id)
                for external_id in external_ids
            ),
            page=page,
            total_pages=total_pages,
        )

    def add_title(self, title: ProviderTitle) -> None:
        self.titles[(title.media_type, title.external_id)] = title

    def add_season(self, season: ProviderSeason, *, external_id: str) -> None:
        self.seasons[(external_id, season.season_number)] = season

    def is_configured(self) -> bool:
        return self.configured

    def fetch_list(
        self,
        media_type: MediaType,
        list_name: ListName,
        page: int,
    ) -> ProviderListPage:
        self.list_calls.append((media_type, list_name, page))
        key = (media_type, list_name, page)
        if key in self.fail_lists:
            raise self.fail_lists[key]
        return self.list_pages.get(
            key,
            ProviderListPage(items=(), page=page, total_pages=page),
        )

    def fetch_title(self, media_type: MediaType, external_id: str) -> ProviderTitle:
        self.title_calls.append((media_type, external_id))
        key = (media_type, external_id)
        if key in self.fail_titles:
            raise self.fail_titles[key]
        return self.titles[key]

    def fetch_season(self, external_id: str, season_number: int) -> ProviderSeason:
        self.season_calls.append((external_id, season_number))
        key = (external_id, season_number)
        if key in self.fail_seasons:
            raise self.fail_seasons[key]
        return self.seasons[key]


def fight_club_title(**overrides: Any) -> ProviderTitle:
    title = ProviderTitle(
        media_type="movie",
        external_id="550",
        original_title="Fight Club",
        original_language="en",
        status="released",
        first_release_date=date(1999, 10, 15),
        popularity=Decimal("100.500"),
        vote_average=Decimal("8.4"),
        vote_count=30000,
        poster_url="https://image.tmdb.org/t/p/w500/fight-club.jpg",
        backdrop_url="https://image.tmdb.org/t/p/w780/fight-club-backdrop.jpg",
        translations=(
            ProviderTitleTranslation(
                locale="en",
                title="Fight Club",
                overview="An insomniac office worker forms an underground fight club.",
                tagline="Mischief. Mayhem. Soap.",
            ),
            ProviderTitleTranslation(
                locale="fa",
                title="باشگاه مشت‌زنی",
                overview="یک کارمند بی‌خواب باشگاه زیرزمینی مشت‌زنی راه می‌اندازد.",
                tagline="شیطنت. هرج‌ومرج. صابون.",
            ),
        ),
        genres=(
            ProviderGenre(external_id="18", name="Drama"),
            ProviderGenre(external_id="53", name="Thriller"),
        ),
        credits=(
            ProviderCredit(
                person_external_id=PERSON_NORTON,
                name="Edward Norton",
                known_for_department="Acting",
                profile_url="https://image.tmdb.org/t/p/w185/norton.jpg",
                popularity=Decimal("20.000"),
                credit_type="cast",
                character_name="The Narrator",
                job=None,
                department=None,
                billing_order=0,
            ),
            ProviderCredit(
                person_external_id=PERSON_PITT,
                name="Brad Pitt",
                known_for_department="Acting",
                profile_url="https://image.tmdb.org/t/p/w185/pitt.jpg",
                popularity=Decimal("30.000"),
                credit_type="cast",
                character_name="Tyler Durden",
                job=None,
                department=None,
                billing_order=1,
            ),
            ProviderCredit(
                person_external_id=PERSON_FINCHER,
                name="David Fincher",
                known_for_department="Directing",
                profile_url=None,
                popularity=Decimal("10.000"),
                credit_type="crew",
                character_name=None,
                job="Director",
                department="Directing",
                billing_order=None,
            ),
        ),
        videos=(
            ProviderVideo(
                provider="youtube",
                external_video_id="fcTRAILER01",
                video_type="trailer",
                name="Fight Club Trailer",
                language="en",
                is_official=True,
                published_at=datetime(2015, 1, 1, tzinfo=UTC),
                thumbnail_url=None,
            ),
            ProviderVideo(
                provider="youtube",
                external_video_id="fcUNOFFIC1",
                video_type="clip",
                name="Unofficial clip",
                language="en",
                is_official=False,
                published_at=None,
                thumbnail_url=None,
            ),
        ),
        imdb_id="tt0137523",
        runtime_minutes=139,
        budget=63000000,
        revenue=101200000,
    )
    return replace(title, **overrides) if overrides else title


def breaking_bad_title(**overrides: Any) -> ProviderTitle:
    title = ProviderTitle(
        media_type="tv_show",
        external_id="1399",
        original_title="Breaking Bad",
        original_language="en",
        status="ended",
        first_release_date=date(2008, 1, 20),
        popularity=Decimal("200.000"),
        vote_average=Decimal("8.9"),
        vote_count=12000,
        poster_url="https://image.tmdb.org/t/p/w500/breaking-bad.jpg",
        backdrop_url="https://image.tmdb.org/t/p/w780/breaking-bad-backdrop.jpg",
        translations=(
            ProviderTitleTranslation(
                locale="en",
                title="Breaking Bad",
                overview="A chemistry teacher turns to manufacturing drugs.",
                tagline="Remember my name.",
            ),
            ProviderTitleTranslation(
                locale="fa",
                title="بریکینگ بد",
                overview="یک معلم شیمی به تولید مواد مخدر روی می‌آورد.",
                tagline="اسم من را به یاد داشته باش.",
            ),
        ),
        genres=(
            ProviderGenre(external_id="18", name="Drama"),
            ProviderGenre(external_id="80", name="Crime"),
        ),
        credits=(
            ProviderCredit(
                person_external_id=PERSON_CRANSTON,
                name="Bryan Cranston",
                known_for_department="Acting",
                profile_url="https://image.tmdb.org/t/p/w185/cranston.jpg",
                popularity=Decimal("25.000"),
                credit_type="cast",
                character_name="Walter White",
                job=None,
                department=None,
                billing_order=0,
            ),
            ProviderCredit(
                person_external_id=PERSON_GILLIGAN,
                name="Vince Gilligan",
                known_for_department="Production",
                profile_url=None,
                popularity=Decimal("5.000"),
                credit_type="crew",
                character_name=None,
                job="Creator",
                department="Production",
                billing_order=None,
            ),
        ),
        videos=(
            ProviderVideo(
                provider="youtube",
                external_video_id="bbTRAILER01",
                video_type="teaser",
                name="Breaking Bad Teaser",
                language="en",
                is_official=True,
                published_at=datetime(2013, 8, 1, tzinfo=UTC),
                thumbnail_url=None,
            ),
        ),
        imdb_id="tt0903747",
        last_air_date=date(2013, 9, 29),
        number_of_seasons=2,
        number_of_episodes=3,
        in_production=False,
        seasons=(
            ProviderSeasonRef(
                season_number=1,
                name="Season 1",
                overview=None,
                air_date=date(2008, 1, 20),
                episode_count=2,
                poster_url=None,
            ),
            ProviderSeasonRef(
                season_number=2,
                name="Season 2",
                overview=None,
                air_date=date(2009, 3, 8),
                episode_count=1,
                poster_url=None,
            ),
        ),
    )
    return replace(title, **overrides) if overrides else title


def breaking_bad_season_one() -> ProviderSeason:
    return ProviderSeason(
        season_number=1,
        name="Season 1",
        overview="The first season.",
        air_date=date(2008, 1, 20),
        episode_count=2,
        poster_url="https://image.tmdb.org/t/p/w500/bb-s1.jpg",
        translations=(
            ProviderTextTranslation(
                locale="en",
                text="Season 1",
                overview="The first season.",
            ),
            ProviderTextTranslation(
                locale="fa",
                text="فصل اول",
                overview="فصل نخست.",
            ),
        ),
        episodes=(
            ProviderEpisode(
                episode_number=1,
                translations=(
                    ProviderTextTranslation(
                        locale="en",
                        text="Pilot",
                        overview="Walter White receives a diagnosis.",
                    ),
                    ProviderTextTranslation(
                        locale="fa",
                        text="قسمت آزمایشی",
                        overview="والتر وایت تشخیص بیماری می‌گیرد.",
                    ),
                ),
                air_date=date(2008, 1, 20),
                runtime_minutes=58,
                still_url="https://image.tmdb.org/t/p/w300/pilot.jpg",
            ),
            ProviderEpisode(
                episode_number=2,
                translations=(
                    ProviderTextTranslation(
                        locale="en",
                        text="Cat's in the Bag...",
                        overview="The aftermath of the first cook.",
                    ),
                ),
                air_date=date(2008, 1, 27),
                runtime_minutes=48,
                still_url=None,
            ),
        ),
    )


def breaking_bad_season_two(**overrides: Any) -> ProviderSeason:
    season = ProviderSeason(
        season_number=2,
        name="Season 2",
        overview="The second season.",
        air_date=date(2009, 3, 8),
        episode_count=1,
        poster_url=None,
        translations=(),
        episodes=(
            ProviderEpisode(
                episode_number=1,
                translations=(
                    ProviderTextTranslation(
                        locale="en",
                        text="Seven Thirty-Seven",
                        overview="Walt and Jesse try to recover their money.",
                    ),
                ),
                air_date=date(2009, 3, 8),
                runtime_minutes=47,
                still_url=None,
            ),
        ),
    )
    return replace(season, **overrides) if overrides else season


def base_catalog_provider() -> FakeCatalogProvider:
    provider = FakeCatalogProvider()
    provider.set_list("movie", "popular", ["550"])
    provider.set_list("movie", "top_rated", ["550"])
    provider.set_list("tv_show", "popular", ["1399"])
    provider.set_list("tv_show", "top_rated", ["1399"])
    provider.add_title(fight_club_title())
    provider.add_title(breaking_bad_title())
    provider.add_season(breaking_bad_season_one(), external_id="1399")
    provider.add_season(breaking_bad_season_two(), external_id="1399")
    return provider


def simple_movie(
    external_id: str,
    *,
    original_title: str,
    original_language: str,
    translations: tuple[ProviderTitleTranslation, ...] = (),
    popularity: Decimal = Decimal("10.000"),
    credits: tuple[ProviderCredit, ...] = (),
) -> ProviderTitle:
    return ProviderTitle(
        media_type="movie",
        external_id=external_id,
        original_title=original_title,
        original_language=original_language,
        status="released",
        first_release_date=date(2020, 1, 1),
        popularity=popularity,
        vote_average=Decimal("7.0"),
        vote_count=100,
        poster_url=None,
        backdrop_url=None,
        translations=translations,
        genres=(),
        credits=credits,
        videos=(),
        imdb_id=None,
        runtime_minutes=90,
    )
