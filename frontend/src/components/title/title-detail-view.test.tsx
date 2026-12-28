import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { TitleDetailView } from "@/components/title/title-detail-view";
import { getMessages } from "@/i18n/config";
import { ApiError } from "@/lib/api/client";
import type {
  AvailabilityOffer,
  EpisodePage,
  TitleAvailability,
  TitleCreditItem,
  TitleDetail,
} from "@/lib/api/schemas";

const hooks = vi.hoisted(() => ({
  useTitleDetail: vi.fn(),
  useTitleAvailability: vi.fn(),
  useTitleCredits: vi.fn(),
  useTitleVideos: vi.fn(),
  useTitleExternalRatings: vi.fn(),
  useTvShowSeasons: vi.fn(),
  useSeasonEpisodes: vi.fn(),
}));

vi.mock("@/lib/api/hooks", () => hooks);

const en = getMessages("en");
const messages = { common: en.common, title: en.title };

function infinite<T>(pages: T[]) {
  return {
    data: { pages, pageParams: pages.map((_, index) => (index === 0 ? null : "cursor")) },
    isPending: false,
    isError: false,
    isFetchNextPageError: false,
    hasNextPage: false,
    isFetching: false,
    isFetchingNextPage: false,
    refetch: vi.fn(),
    fetchNextPage: vi.fn(),
  };
}

function query<T>(data: T) {
  return {
    data,
    isPending: false,
    isError: false,
    isFetching: false,
    refetch: vi.fn(),
  };
}

const emptyPage = { items: [], next_cursor: null };

function credit(overrides: Partial<TitleCreditItem> = {}): TitleCreditItem {
  return {
    id: "c1",
    credit_type: "cast",
    character_name: "Neo",
    job: null,
    department: null,
    billing_order: 1,
    person: {
      id: "p1",
      slug: "keanu-reeves",
      name: "Keanu Reeves",
      localized_locale: "en",
      profile_url: null,
    },
    ...overrides,
  };
}

function movieDetail(overrides: Partial<TitleDetail> = {}): TitleDetail {
  return {
    id: "t1",
    kind: "movie",
    slug: "the-matrix",
    title: "The Matrix",
    original_title: "The Matrix",
    original_language: "en",
    status: "released",
    first_release_date: "1999-03-30",
    popularity: 95,
    vote_average: 8.2,
    vote_count: 1000,
    poster_url: null,
    backdrop_url: null,
    overview: "A hacker learns the truth about his reality.",
    tagline: "Welcome to the Real World",
    localized_locale: "en",
    genres: [{ id: "g1", slug: "sci-fi", name: "Science Fiction", localized_locale: "en" }],
    movie: { runtime_minutes: 136, budget: null, revenue: null },
    tv_show: null,
    ...overrides,
  };
}

function availabilityOffer(
  overrides: Partial<AvailabilityOffer> = {},
): AvailabilityOffer {
  return {
    id: "a1",
    provider: {
      id: "p1",
      slug: "fixture-streamer",
      name: "Fixture Streamer",
      logo_url: null,
      homepage_url: "https://fixture-streamer.test/",
      integration_type: "deep_link",
    },
    region: "US",
    offer_type: "flatrate",
    quality: "hd",
    deep_link_url:
      "https://www.themoviedb.org/movie/603/watch?locale=US&provider=fixture-streamer",
    available_from: null,
    available_to: null,
    last_verified_at: "2026-01-01T00:00:00Z",
    playback: {
      mode: "deep_link",
      playable: true,
      embed_allowed: false,
      watch_party_allowed: false,
      session_required: false,
    },
    ...overrides,
  };
}

function availability(items: AvailabilityOffer[]): TitleAvailability {
  return { title_id: "t1", region: "US", items };
}

function tvDetail(): TitleDetail {
  return movieDetail({
    id: "t2",
    kind: "tv_show",
    slug: "severance",
    title: "Severance",
    original_title: "Severance",
    status: "returning_series",
    first_release_date: "2022-02-18",
    overview: "Work-life balance, severed.",
    genres: [],
    movie: null,
    tv_show: {
      last_air_date: "2024-05-01",
      number_of_seasons: 3,
      number_of_episodes: 24,
      in_production: true,
    },
  });
}

describe("TitleDetailView", () => {
  beforeEach(() => {
    hooks.useTitleDetail.mockReset();
    hooks.useTitleAvailability.mockReset();
    hooks.useTitleCredits.mockReset();
    hooks.useTitleVideos.mockReset();
    hooks.useTitleExternalRatings.mockReset();
    hooks.useTvShowSeasons.mockReset();
    hooks.useSeasonEpisodes.mockReset();

    hooks.useTitleAvailability.mockReturnValue(query(availability([])));
    hooks.useTitleCredits.mockReturnValue(infinite([emptyPage]));
    hooks.useTitleVideos.mockReturnValue(query(emptyPage));
    hooks.useTitleExternalRatings.mockReturnValue(query(emptyPage));
    hooks.useTvShowSeasons.mockReturnValue(query(emptyPage));
    hooks.useSeasonEpisodes.mockReturnValue(infinite<EpisodePage>([emptyPage]));
  });

  it("shows a loading state while the title is pending", () => {
    hooks.useTitleDetail.mockReturnValue({ isPending: true, isError: false });

    render(<TitleDetailView locale="en" identifier="the-matrix" messages={messages} />);

    const loading = screen.getByTestId("title-loading");
    expect(within(loading).getByRole("status")).toHaveTextContent(en.title.loadingLabel);
  });

  it("renders a movie with metadata, genres, credits, official videos, and ratings", () => {
    hooks.useTitleDetail.mockReturnValue(query(movieDetail()));
    hooks.useTitleCredits.mockReturnValue(
      infinite([
        {
          items: [
            credit(),
            credit({
              id: "c2",
              credit_type: "crew",
              character_name: null,
              job: "Director",
              department: "Directing",
              billing_order: null,
              person: {
                id: "p2",
                slug: "lana-wachowski",
                name: "Lana Wachowski",
                localized_locale: "en",
                profile_url: null,
              },
            }),
          ],
          next_cursor: null,
        },
      ]),
    );
    hooks.useTitleVideos.mockReturnValue(
      query({
        items: [
          {
            id: "v1",
            provider: "YouTube",
            external_video_id: "abc123",
            video_type: "Trailer",
            name: "Official Trailer",
            language: "en",
            is_official: true,
            published_at: null,
            thumbnail_url: null,
          },
          {
            id: "v2",
            provider: "YouTube",
            external_video_id: "leaked123",
            video_type: "Clip",
            name: "Leaked clip",
            language: "en",
            is_official: false,
            published_at: null,
            thumbnail_url: null,
          },
        ],
        next_cursor: null,
      }),
    );
    hooks.useTitleExternalRatings.mockReturnValue(
      query({
        items: [
          {
            provider: "imdb",
            score: 8.7,
            max_score: 10,
            vote_count: 2000000,
            source_url: "https://www.imdb.com/title/tt0133093",
            fetched_at: "2026-01-01T00:00:00Z",
          },
          {
            provider: "unsafe_source",
            score: 5,
            max_score: 10,
            vote_count: null,
            source_url: "javascript:alert(1)",
            fetched_at: "2026-01-01T00:00:00Z",
          },
        ],
        next_cursor: null,
      }),
    );

    render(<TitleDetailView locale="en" identifier="the-matrix" messages={messages} />);

    expect(screen.getByTestId("title-detail")).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { level: 1, name: "The Matrix" }),
    ).toBeInTheDocument();
    expect(screen.getByText("A hacker learns the truth about his reality.")).toBeInTheDocument();
    expect(screen.getByText(/Welcome to the Real World/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Science Fiction" })).toHaveAttribute(
      "href",
      "/en/search?genre=sci-fi",
    );
    expect(screen.getByText("8.2")).toBeInTheDocument();

    // Playback is honestly unavailable without an authorized provider.
    const playback = screen.getByTestId("playback-unavailable");
    expect(within(playback).getByText(en.title.watchUnavailableTitle)).toBeInTheDocument();
    expect(
      within(playback).getByText(en.title.watchUnavailableDescription),
    ).toBeInTheDocument();

    // Credits split cast and crew and link to person pages.
    expect(screen.getByRole("heading", { level: 3, name: en.title.castHeading })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 3, name: en.title.crewHeading })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Keanu Reeves" })).toHaveAttribute(
      "href",
      "/en/people/keanu-reeves",
    );
    expect(screen.getByText("Neo")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Lana Wachowski" })).toHaveAttribute(
      "href",
      "/en/people/lana-wachowski",
    );
    expect(screen.getByText("Director · Directing")).toBeInTheDocument();

    // Only official YouTube videos open externally with safe rel attributes.
    const videoLink = screen.getByRole("link", { name: /Official Trailer/ });
    expect(videoLink).toHaveAttribute("href", "https://www.youtube.com/watch?v=abc123");
    expect(videoLink).toHaveAttribute("target", "_blank");
    expect(videoLink).toHaveAttribute("rel", "noopener noreferrer");
    expect(screen.queryByText("Leaked clip")).not.toBeInTheDocument();

    // External ratings show scores and only render safe source links.
    expect(screen.getByText("imdb")).toBeInTheDocument();
    expect(screen.getByText("8.7")).toBeInTheDocument();
    const sourceLink = screen.getByRole("link", { name: en.title.sourceLink });
    expect(sourceLink).toHaveAttribute("href", "https://www.imdb.com/title/tt0133093");
    expect(sourceLink).toHaveAttribute("rel", "noopener noreferrer");
    expect(screen.getByText("unsafe source")).toBeInTheDocument();
    expect(
      screen.getAllByRole("link", { name: en.title.sourceLink }),
    ).toHaveLength(1);

    // Movies do not render the TV seasons section.
    expect(
      screen.queryByRole("heading", { level: 2, name: en.title.seasonsHeading }),
    ).not.toBeInTheDocument();
  });

  it("renders TV seasons and loads episodes lazily when a season is expanded", async () => {
    hooks.useTitleDetail.mockReturnValue(query(tvDetail()));
    hooks.useTvShowSeasons.mockReturnValue(
      query({
        items: [
          {
            id: "s1",
            title_id: "t2",
            season_number: 1,
            name: "Season 1",
            overview: "First season overview",
            localized_locale: "en",
            air_date: "2022-02-18",
            episode_count: 2,
            poster_url: null,
          },
        ],
        next_cursor: null,
      }),
    );
    hooks.useSeasonEpisodes.mockReturnValue(
      infinite<EpisodePage>([
        {
          items: [
            {
              id: "e1",
              title_id: "t2",
              season_id: "s1",
              season_number: 1,
              episode_number: 1,
              name: "Good News About Hell",
              overview: "It begins.",
              localized_locale: "en",
              air_date: "2022-02-18",
              runtime_minutes: 50,
              still_url: null,
            },
          ],
          next_cursor: null,
        },
      ]),
    );

    const user = userEvent.setup();
    render(<TitleDetailView locale="en" identifier="severance" messages={messages} />);

    expect(
      screen.getByRole("heading", { level: 2, name: en.title.seasonsHeading }),
    ).toBeInTheDocument();
    const toggle = screen.getByRole("button", { name: /Season 1/ });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(toggle).toHaveAttribute("aria-controls", "season-s1-episodes");
    expect(screen.queryByText("Good News About Hell")).not.toBeInTheDocument();

    await user.click(toggle);

    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(hooks.useSeasonEpisodes).toHaveBeenLastCalledWith("en", "s1", true);
    const region = document.getElementById("season-s1-episodes");
    expect(region).not.toBeNull();
    expect(within(region!).getByText("Good News About Hell")).toBeInTheDocument();
    expect(within(region!).getByText("It begins.")).toBeInTheDocument();
    expect(within(region!).getByText("Episode 1")).toBeInTheDocument();
    expect(within(region!).getByText("50 min")).toBeInTheDocument();
  });

  it("renders permitted where-to-watch offers and suppresses disallowed or unsafe ones", () => {
    hooks.useTitleDetail.mockReturnValue(query(movieDetail()));
    hooks.useTitleAvailability.mockReturnValue(
      query(
        availability([
          availabilityOffer({
            id: "a1",
            playback: {
              mode: "deep_link",
              playable: true,
              embed_allowed: false,
              watch_party_allowed: true,
              session_required: false,
            },
          }),
          availabilityOffer({
            id: "a2",
            provider: {
              id: "p2",
              slug: "fixture-rental",
              name: "Fixture Rental",
              logo_url: null,
              homepage_url: null,
              integration_type: "manual",
            },
            offer_type: "rent",
            quality: "unknown",
            deep_link_url: "https://www.themoviedb.org/movie/603/watch?locale=US&rent=1",
            playback: {
              mode: "manual",
              playable: true,
              embed_allowed: false,
              watch_party_allowed: false,
              session_required: false,
            },
          }),
          // Non-HTTPS links are suppressed even when the API says playable.
          availabilityOffer({
            id: "a3",
            provider: {
              id: "p3",
              slug: "unsafe-link",
              name: "Unsafe Link",
              logo_url: null,
              homepage_url: null,
              integration_type: "deep_link",
            },
            deep_link_url: "javascript:alert(1)",
          }),
          // Providers the server marks non-playable never render.
          availabilityOffer({
            id: "a4",
            provider: {
              id: "p4",
              slug: "blocked-partner",
              name: "Blocked Partner",
              logo_url: null,
              homepage_url: null,
              integration_type: "partner_api",
            },
            deep_link_url: null,
            playback: {
              mode: "partner_api",
              playable: false,
              embed_allowed: false,
              watch_party_allowed: false,
              session_required: true,
            },
          }),
        ]),
      ),
    );

    render(<TitleDetailView locale="en" identifier="the-matrix" messages={messages} />);

    expect(screen.getByTestId("availability-region")).toHaveTextContent(
      en.title.availabilityRegion.replace("{region}", "US"),
    );
    expect(screen.queryByTestId("playback-unavailable")).not.toBeInTheDocument();
    const offers = screen.getAllByTestId("availability-offer");
    expect(offers).toHaveLength(2);
    expect(screen.queryByText("Unsafe Link")).not.toBeInTheDocument();
    expect(screen.queryByText("Blocked Partner")).not.toBeInTheDocument();

    expect(within(offers[0]!).getByText("Fixture Streamer")).toBeInTheDocument();
    expect(
      within(offers[0]!).getByText(en.title.offerTypeLabels.flatrate),
    ).toBeInTheDocument();
    expect(within(offers[0]!).getByText(en.title.qualityLabels.hd)).toBeInTheDocument();
    expect(
      within(offers[0]!).getByText(en.title.watchPartyEligible),
    ).toBeInTheDocument();
    const primaryLink = within(offers[0]!).getByRole("link", {
      name: en.title.openOnProvider.replace("{provider}", "Fixture Streamer"),
    });
    expect(primaryLink).toHaveAttribute(
      "href",
      "https://www.themoviedb.org/movie/603/watch?locale=US&provider=fixture-streamer",
    );
    expect(primaryLink).toHaveAttribute("target", "_blank");
    expect(primaryLink).toHaveAttribute("rel", "noopener noreferrer");

    expect(within(offers[1]!).getByText("Fixture Rental")).toBeInTheDocument();
    expect(within(offers[1]!).getByText(en.title.offerTypeLabels.rent)).toBeInTheDocument();
    // Unknown quality renders no quality badge.
    expect(
      within(offers[1]!).queryByText(en.title.qualityLabels.sd),
    ).not.toBeInTheDocument();
    expect(
      within(offers[1]!).queryByText(en.title.qualityLabels.hd),
    ).not.toBeInTheDocument();
    expect(
      within(offers[1]!).queryByText(en.title.qualityLabels.uhd),
    ).not.toBeInTheDocument();
    expect(
      within(offers[1]!).queryByText(en.title.watchPartyEligible),
    ).not.toBeInTheDocument();
    expect(
      within(offers[1]!).getByRole("link", {
        name: en.title.openOnProvider.replace("{provider}", "Fixture Rental"),
      }),
    ).toHaveAttribute("href", "https://www.themoviedb.org/movie/603/watch?locale=US&rent=1");

    expect(screen.getByText(en.title.availabilityDisclaimer)).toBeInTheDocument();
  });

  it("shows a loading state while availability is pending", () => {
    hooks.useTitleDetail.mockReturnValue(query(movieDetail()));
    hooks.useTitleAvailability.mockReturnValue({
      isPending: true,
      isError: false,
      isFetching: true,
      refetch: vi.fn(),
    });

    render(<TitleDetailView locale="en" identifier="the-matrix" messages={messages} />);

    const availabilitySection = screen.getByTestId("title-availability");
    expect(within(availabilitySection).getByRole("status")).toHaveTextContent(
      en.common.loading,
    );
    expect(screen.queryByTestId("playback-unavailable")).not.toBeInTheDocument();
  });

  it("renders an availability error with retry", async () => {
    const refetch = vi.fn();
    hooks.useTitleDetail.mockReturnValue(query(movieDetail()));
    hooks.useTitleAvailability.mockReturnValue({
      isPending: false,
      isError: true,
      isFetching: false,
      refetch,
      error: new ApiError({ status: 503, code: "unavailable", message: "down" }),
    });

    render(<TitleDetailView locale="en" identifier="the-matrix" messages={messages} />);

    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent(en.title.availabilityError);
    expect(screen.queryByTestId("playback-unavailable")).not.toBeInTheDocument();
    await userEvent
      .setup()
      .click(within(alert).getByRole("button", { name: en.common.retry }));
    expect(refetch).toHaveBeenCalledTimes(1);
  });

  it("renders an honest not-found state for 404 responses", () => {
    hooks.useTitleDetail.mockReturnValue({
      isPending: false,
      isError: true,
      refetch: vi.fn(),
      error: new ApiError({ status: 404, code: "not_found", message: "missing" }),
    });

    render(<TitleDetailView locale="en" identifier="missing" messages={messages} />);

    const notFound = screen.getByTestId("title-not-found");
    expect(within(notFound).getByRole("heading", { level: 1 })).toHaveTextContent(
      en.title.notFoundTitle,
    );
    expect(screen.getByRole("link", { name: en.common.backToSearch })).toHaveAttribute(
      "href",
      "/en/search",
    );
  });

  it("renders an error state with retry for non-404 failures", async () => {
    const refetch = vi.fn();
    hooks.useTitleDetail.mockReturnValue({
      isPending: false,
      isError: true,
      isFetching: false,
      refetch,
      error: new ApiError({ status: 503, code: "unavailable", message: "down" }),
    });

    render(<TitleDetailView locale="en" identifier="the-matrix" messages={messages} />);

    const error = screen.getByTestId("title-error");
    expect(within(error).getByRole("heading", { level: 1 })).toHaveTextContent(
      en.title.errorTitle,
    );
    await userEvent.setup().click(within(error).getByRole("button", { name: en.common.retry }));
    expect(refetch).toHaveBeenCalledTimes(1);
  });
});
