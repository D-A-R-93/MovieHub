import { expect, test, type Page, type Route } from "@playwright/test";

const TMDB_ATTRIBUTION =
  "This product uses the TMDB API but is not endorsed or certified by TMDB.";

type Json = Record<string, unknown>;

async function fulfillJson(route: Route, body: Json, status = 200) {
  await route.fulfill({
    status,
    contentType: "application/json",
    body: JSON.stringify(body),
  });
}

function emptyPage() {
  return { items: [], next_cursor: null };
}

function titleSummary(overrides: Json = {}) {
  return {
    id: "title-matrix",
    kind: "movie",
    slug: "the-matrix",
    title: "The Matrix",
    original_title: "The Matrix",
    original_language: "en",
    status: "released",
    first_release_date: "1999-03-30",
    popularity: 95.5,
    vote_average: 8.2,
    vote_count: 25000,
    poster_url: null,
    backdrop_url: null,
    overview: "A hacker learns the truth about his reality.",
    tagline: "Welcome to the Real World",
    localized_locale: "en",
    ...overrides,
  };
}

function movieDetail(overrides: Json = {}) {
  return {
    ...titleSummary(),
    genres: [
      {
        id: "genre-sci-fi",
        slug: "sci-fi",
        name: "Science Fiction",
        localized_locale: "en",
      },
    ],
    movie: { runtime_minutes: 136, budget: null, revenue: null },
    tv_show: null,
    ...overrides,
  };
}

function tvDetail() {
  return {
    ...titleSummary({
      id: "title-severance",
      kind: "tv_show",
      slug: "severance",
      title: "Severance",
      original_title: "Severance",
      status: "returning_series",
      first_release_date: "2022-02-18",
      overview: "Work-life balance, severed.",
      tagline: null,
    }),
    genres: [],
    movie: null,
    tv_show: {
      last_air_date: "2024-05-01",
      number_of_seasons: 3,
      number_of_episodes: 24,
      in_production: true,
    },
  };
}

function creditItem(overrides: Json = {}) {
  return {
    id: "credit-1",
    credit_type: "cast",
    character_name: "Neo",
    job: null,
    department: null,
    billing_order: 1,
    person: {
      id: "person-keanu",
      slug: "keanu-reeves",
      name: "Keanu Reeves",
      localized_locale: "en",
      profile_url: null,
    },
    ...overrides,
  };
}

function availabilityOffer(overrides: Json = {}) {
  return {
    id: "availability-1",
    provider: {
      id: "provider-fixture",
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

function personDetail(overrides: Json = {}) {
  return {
    id: "person-nolan",
    slug: "christopher-nolan",
    name: "Christopher Nolan",
    original_name: "Christopher Nolan",
    localized_locale: "en",
    known_for_department: "Directing",
    profile_url: null,
    popularity: 90,
    biography: "Christopher Nolan is a filmmaker known for ambitious cinema.",
    birthday: "1970-07-30",
    deathday: null,
    place_of_birth: "London, England",
    ...overrides,
  };
}

function personCredit(overrides: Json = {}) {
  return {
    id: "person-credit-1",
    credit_type: "crew",
    character_name: null,
    job: "Director",
    department: "Directing",
    billing_order: null,
    title: {
      id: "title-inception",
      kind: "movie",
      slug: "inception",
      title: "Inception",
      localized_locale: "en",
      poster_url: null,
      first_release_date: "2010-07-16",
    },
    ...overrides,
  };
}

function notFound(route: Route) {
  return fulfillJson(
    route,
    {
      error: {
        code: "not_found",
        message: "Not found",
        request_id: "e2e-request",
      },
    },
    404,
  );
}

async function mockCatalogApi(page: Page, handlers: Record<string, () => Json>) {
  await page.route("**/api/v1/**", async (route) => {
    const { pathname } = new URL(route.request().url());
    const handler = handlers[pathname];
    if (!handler) {
      await notFound(route);
      return;
    }
    await fulfillJson(route, handler());
  });
}

test.describe("real backend responses", () => {
  test("unknown titles and people resolve to honest not-found states", async ({
    page,
    request,
  }) => {
    const apiResponse = await request.get("/api/v1/titles/does-not-exist?locale=en");
    expect(apiResponse.status()).toBe(404);
    const apiBody = (await apiResponse.json()) as {
      error: { code: string; request_id: string };
    };
    expect(apiBody.error.code).toBe("not_found");
    expect(typeof apiBody.error.request_id).toBe("string");

    await page.goto("/en/titles/does-not-exist");
    const missingTitle = page.getByTestId("title-not-found");
    await expect(missingTitle).toBeVisible({ timeout: 20_000 });
    await expect(
      missingTitle.getByRole("heading", { level: 1, name: "Title not found" }),
    ).toBeVisible();
    await expect(
      missingTitle.getByRole("link", { name: "Back to explore" }),
    ).toHaveAttribute("href", "/en/search");

    await page.goto("/fa/titles/does-not-exist");
    const missingTitleFa = page.getByTestId("title-not-found");
    await expect(missingTitleFa).toBeVisible({ timeout: 20_000 });
    await expect(
      missingTitleFa.getByRole("heading", { level: 1, name: "عنوان پیدا نشد" }),
    ).toBeVisible();
    await expect(page.locator("html")).toHaveAttribute("dir", "rtl");

    await page.goto("/en/people/does-not-exist");
    const missingPerson = page.getByTestId("person-not-found");
    await expect(missingPerson).toBeVisible({ timeout: 20_000 });
    await expect(
      missingPerson.getByRole("heading", { level: 1, name: "Person not found" }),
    ).toBeVisible();
  });
});

test.describe("populated catalog UI with mocked API fixtures", () => {
  test("home renders populated rails instead of the empty-catalog notice", async ({
    page,
  }) => {
    await mockCatalogApi(page, {
      "/api/v1/movies": () => ({
        items: [titleSummary()],
        next_cursor: null,
      }),
      "/api/v1/tv-shows": () => ({
        items: [
          titleSummary({
            id: "title-severance",
            kind: "tv_show",
            slug: "severance",
            title: "Severance",
            first_release_date: "2022-02-18",
            vote_count: 0,
            vote_average: 0,
          }),
        ],
        next_cursor: null,
      }),
    });

    await page.goto("/en");

    await expect(page.getByTestId("title-card")).toHaveCount(4);
    await expect(page.getByTestId("catalog-empty")).toHaveCount(0);

    const popularMovies = page.getByTestId("rail-popular-movies");
    await expect(
      popularMovies.getByRole("link", { name: /The Matrix/ }),
    ).toHaveAttribute("href", "/en/titles/the-matrix");
    await expect(
      popularMovies.getByRole("link", { name: "View all" }),
    ).toHaveAttribute("href", "/en/search?kind=movie");

    const popularTv = page.getByTestId("rail-popular-tv");
    await expect(
      popularTv.getByRole("link", { name: /Severance/ }),
    ).toHaveAttribute("href", "/en/titles/severance");
    await expect(
      page.getByRole("contentinfo").getByText(TMDB_ATTRIBUTION, { exact: true }),
    ).toBeVisible();
  });

  test("movie detail renders metadata, cast/crew, official videos, ratings, and permitted where-to-watch links", async ({
    page,
  }) => {
    await mockCatalogApi(page, {
      "/api/v1/titles/the-matrix": () => movieDetail(),
      "/api/v1/titles/the-matrix/availability": () => ({
        title_id: "title-matrix",
        region: "US",
        items: [
          availabilityOffer({
            playback: {
              mode: "deep_link",
              playable: true,
              embed_allowed: false,
              watch_party_allowed: true,
              session_required: false,
            },
          }),
          availabilityOffer({
            id: "availability-unsafe",
            provider: {
              id: "provider-unsafe",
              slug: "unsafe-provider",
              name: "Unsafe Provider",
              logo_url: null,
              homepage_url: null,
              integration_type: "deep_link",
            },
            deep_link_url: "javascript:alert(1)",
          }),
          availabilityOffer({
            id: "availability-blocked",
            provider: {
              id: "provider-blocked",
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
        ],
      }),
      "/api/v1/titles/the-matrix/credits": () => ({
        items: [
          creditItem(),
          creditItem({
            id: "credit-2",
            credit_type: "crew",
            character_name: null,
            job: "Director",
            department: "Directing",
            billing_order: null,
            person: {
              id: "person-lana",
              slug: "lana-wachowski",
              name: "Lana Wachowski",
              localized_locale: "en",
              profile_url: null,
            },
          }),
        ],
        next_cursor: null,
      }),
      "/api/v1/titles/the-matrix/videos": () => ({
        items: [
          {
            id: "video-1",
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
            id: "video-2",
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
      "/api/v1/titles/the-matrix/external-ratings": () => ({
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
    });

    await page.goto("/en/titles/the-matrix");

    await expect(page.getByTestId("title-detail")).toBeVisible({
      timeout: 20_000,
    });
    await expect(
      page.getByRole("heading", { level: 1, name: "The Matrix" }),
    ).toBeVisible();
    await expect(
      page.getByText("A hacker learns the truth about his reality."),
    ).toBeVisible();
    await expect(
      page.getByRole("link", { name: "Science Fiction" }),
    ).toHaveAttribute("href", "/en/search?genre=sci-fi");
    await expect(page.getByText("8.2")).toBeVisible();

    const availability = page.getByTestId("title-availability");
    await expect(
      availability.getByTestId("availability-region"),
    ).toContainText("Available in US");
    await expect(availability.getByTestId("availability-offer")).toHaveCount(1);
    await expect(
      availability.getByText("Unsafe Provider"),
    ).toHaveCount(0);
    await expect(
      availability.getByText("Blocked Partner"),
    ).toHaveCount(0);
    await expect(
      availability.getByText("Watch party eligible"),
    ).toBeVisible();
    const providerLink = availability.getByRole("link", {
      name: "Watch on Fixture Streamer",
    });
    await expect(providerLink).toHaveAttribute(
      "href",
      "https://www.themoviedb.org/movie/603/watch?locale=US&provider=fixture-streamer",
    );
    await expect(providerLink).toHaveAttribute("target", "_blank");
    await expect(providerLink).toHaveAttribute("rel", "noopener noreferrer");
    await expect(availability).toContainText(
      "MovieHub does not host or stream video.",
    );
    await expect(page.getByTestId("playback-unavailable")).toHaveCount(0);

    await expect(
      page.getByRole("link", { name: "Keanu Reeves" }),
    ).toHaveAttribute("href", "/en/people/keanu-reeves");
    await expect(
      page.getByRole("link", { name: "Lana Wachowski" }),
    ).toHaveAttribute("href", "/en/people/lana-wachowski");

    const officialVideo = page.getByRole("link", { name: /Official Trailer/ });
    await expect(officialVideo).toHaveAttribute(
      "href",
      "https://www.youtube.com/watch?v=abc123",
    );
    await expect(officialVideo).toHaveAttribute("target", "_blank");
    await expect(officialVideo).toHaveAttribute("rel", "noopener noreferrer");
    await expect(page.getByText("Leaked clip")).toHaveCount(0);

    await expect(page.getByText("imdb")).toBeVisible();
    await expect(page.getByText("8.7")).toBeVisible();
    const sourceLinks = page.getByRole("link", { name: "Source" });
    await expect(sourceLinks).toHaveCount(1);
    await expect(sourceLinks).toHaveAttribute(
      "href",
      "https://www.imdb.com/title/tt0133093",
    );
    await expect(sourceLinks).toHaveAttribute("rel", "noopener noreferrer");

    await expect(
      page.getByRole("heading", { level: 2, name: "Seasons and episodes" }),
    ).toHaveCount(0);
    await expect(
      page.getByRole("link", { name: "Back to explore" }),
    ).toHaveAttribute("href", "/en/search");
    await expect(
      page.getByRole("contentinfo").getByText(TMDB_ATTRIBUTION, { exact: true }),
    ).toBeVisible();
  });

  test("TV detail expands a season and lazy-loads its episodes", async ({ page }) => {
    await mockCatalogApi(page, {
      "/api/v1/titles/severance": () => tvDetail(),
      "/api/v1/titles/severance/availability": () => ({
        title_id: "title-severance",
        region: "US",
        items: [],
      }),
      "/api/v1/titles/severance/credits": () => emptyPage(),
      "/api/v1/titles/severance/videos": () => emptyPage(),
      "/api/v1/titles/severance/external-ratings": () => emptyPage(),
      "/api/v1/tv-shows/severance/seasons": () => ({
        items: [
          {
            id: "season-1",
            title_id: "title-severance",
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
      "/api/v1/seasons/season-1/episodes": () => ({
        items: [
          {
            id: "episode-1",
            title_id: "title-severance",
            season_id: "season-1",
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
      }),
    });

    await page.goto("/en/titles/severance");

    await expect(page.getByTestId("title-detail")).toBeVisible({
      timeout: 20_000,
    });
    await expect(
      page.getByRole("heading", { level: 1, name: "Severance" }),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { level: 2, name: "Seasons and episodes" }),
    ).toBeVisible();
    const playback = page.getByTestId("playback-unavailable");
    await expect(playback).toContainText("Playback is not connected yet");
    await expect(playback).toContainText("does not scrape streaming sites");

    const seasonToggle = page.getByRole("button", { name: /Season 1/ });
    await expect(seasonToggle).toHaveAttribute("aria-expanded", "false");
    await expect(seasonToggle).toHaveAttribute(
      "aria-controls",
      "season-season-1-episodes",
    );
    await expect(page.getByText("Good News About Hell")).toHaveCount(0);

    await seasonToggle.click();

    await expect(seasonToggle).toHaveAttribute("aria-expanded", "true");
    const episodesPanel = page.locator("#season-season-1-episodes");
    await expect(episodesPanel).toBeVisible({ timeout: 20_000 });
    await expect(
      episodesPanel.getByText("Good News About Hell"),
    ).toBeVisible();
    await expect(episodesPanel.getByText("It begins.")).toBeVisible();
    await expect(episodesPanel.getByText("Episode 1")).toBeVisible();
    await expect(episodesPanel.getByText("50 min")).toBeVisible();
  });

  test("person detail renders biography, credits, and details", async ({ page }) => {
    await mockCatalogApi(page, {
      "/api/v1/people/christopher-nolan": () => personDetail(),
      "/api/v1/people/christopher-nolan/credits": () => ({
        items: [
          personCredit(),
          personCredit({
            id: "person-credit-2",
            credit_type: "cast",
            character_name: "Himself",
            job: null,
            department: null,
            title: {
              id: "title-oscars",
              kind: "tv_show",
              slug: "the-oscars",
              title: "The Oscars",
              localized_locale: "en",
              poster_url: null,
              first_release_date: null,
            },
          }),
        ],
        next_cursor: null,
      }),
    });

    await page.goto("/en/people/christopher-nolan");

    await expect(page.getByTestId("person-detail")).toBeVisible({
      timeout: 20_000,
    });
    await expect(
      page.getByRole("heading", { level: 1, name: "Christopher Nolan" }),
    ).toBeVisible();
    await expect(
      page.getByText("Christopher Nolan is a filmmaker known for ambitious cinema."),
    ).toBeVisible();
    await expect(page.getByText("London, England")).toBeVisible();

    const cards = page.getByTestId("person-credit-card");
    await expect(cards).toHaveCount(2);
    await expect(
      cards.nth(0).getByRole("link", { name: /Inception/ }),
    ).toHaveAttribute("href", "/en/titles/inception");
    await expect(cards.nth(0).getByText("Director · Directing")).toBeVisible();
    await expect(
      cards.nth(1).getByRole("link", { name: /The Oscars/ }),
    ).toHaveAttribute("href", "/en/titles/the-oscars");
  });

  test("search results paginate with next_cursor and genre options load", async ({
    page,
  }) => {
    const cursors: Array<string | null> = [];

    await page.route("**/api/v1/**", async (route) => {
      const url = new URL(route.request().url());
      if (url.pathname === "/api/v1/search") {
        const cursor = url.searchParams.get("cursor");
        cursors.push(cursor);
        if (cursor === null) {
          await fulfillJson(route, {
            items: [titleSummary()],
            next_cursor: "cursor-2",
          });
        } else {
          await fulfillJson(route, {
            items: [
              titleSummary({
                id: "title-dune",
                slug: "dune",
                title: "Dune",
                original_title: "Dune",
                first_release_date: "2021-10-22",
              }),
            ],
            next_cursor: null,
          });
        }
        return;
      }
      if (url.pathname === "/api/v1/genres") {
        await fulfillJson(route, {
          items: [
            {
              id: "genre-sci-fi",
              slug: "sci-fi",
              name: "Science Fiction",
              localized_locale: "en",
            },
          ],
          next_cursor: null,
        });
        return;
      }
      await notFound(route);
    });

    await page.goto("/en/search?q=matrix");

    await expect(page.getByTestId("title-card")).toHaveCount(1, {
      timeout: 20_000,
    });
    await expect(page.getByLabel("Genre")).toContainText("Science Fiction");
    await expect(page.getByTestId("title-card").first()).toContainText(
      "The Matrix",
    );

    await page.getByRole("button", { name: "Load more results" }).click();

    await expect(page.getByTestId("title-card")).toHaveCount(2);
    await expect(page.getByTestId("title-card").nth(1)).toContainText("Dune");
    await expect(
      page.getByRole("button", { name: "Load more results" }),
    ).toHaveCount(0);
    // TanStack Query may issue the first page more than once in development
    // builds, so assert on the sequence of distinct cursor states instead of
    // an exact request count.
    expect(cursors[0]).toBeNull();
    expect(cursors).toContain("cursor-2");
    expect(cursors[cursors.length - 1]).toBe("cursor-2");
  });

  test("people search results render cards linked to person pages", async ({
    page,
  }) => {
    await page.route("**/api/v1/search/people**", async (route) => {
      await fulfillJson(route, {
        items: [
          {
            ...personDetail(),
            biography: undefined,
            birthday: undefined,
            deathday: undefined,
            place_of_birth: undefined,
          },
        ],
        next_cursor: null,
      });
    });

    await page.goto("/en/search?type=people&q=nolan");

    const cardLink = page.getByRole("link", {
      name: /Christopher Nolan/,
    });
    await expect(cardLink).toBeVisible({ timeout: 20_000 });
    await expect(cardLink).toHaveAttribute(
      "href",
      "/en/people/christopher-nolan",
    );
    await expect(page.getByTestId("people-empty")).toHaveCount(0);
    await expect(page.getByText("Directing")).toBeVisible();
  });
});
