import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { SearchExperience } from "@/components/search/search-experience";
import { getMessages } from "@/i18n/config";
import type {
  PersonPage,
  PersonSummary,
  TitlePage,
  TitleSummary,
} from "@/lib/api/schemas";

const hooks = vi.hoisted(() => ({
  useTitleResults: vi.fn(),
  usePeopleResults: vi.fn(),
  useGenres: vi.fn(),
}));

const router = vi.hoisted(() => ({
  push: vi.fn(),
  searchParams: new URLSearchParams(),
}));

vi.mock("@/lib/api/hooks", () => ({
  useTitleResults: hooks.useTitleResults,
  usePeopleResults: hooks.usePeopleResults,
  useGenres: hooks.useGenres,
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: router.push }),
  useSearchParams: () => router.searchParams,
}));

const en = getMessages("en");
const messages = { common: en.common, search: en.search };

type InfiniteState<T> = {
  data: { pages: T[]; pageParams: Array<string | null> } | undefined;
  isPending: boolean;
  isError: boolean;
  isFetchNextPageError: boolean;
  hasNextPage: boolean;
  isFetching: boolean;
  isFetchingNextPage: boolean;
  refetch: ReturnType<typeof vi.fn>;
  fetchNextPage: ReturnType<typeof vi.fn>;
};

function infinite<T>(pages: T[] | undefined, overrides: Partial<InfiniteState<T>> = {}) {
  return {
    data: pages
      ? { pages, pageParams: pages.map((_, index) => (index === 0 ? null : "cursor")) }
      : undefined,
    isPending: pages === undefined,
    isError: false,
    isFetchNextPageError: false,
    hasNextPage: false,
    isFetching: false,
    isFetchingNextPage: false,
    refetch: vi.fn(),
    fetchNextPage: vi.fn(),
    ...overrides,
  };
}

function titlePage(items: TitleSummary[], next_cursor: string | null = null): TitlePage {
  return { items, next_cursor };
}

function title(overrides: Partial<TitleSummary> = {}): TitleSummary {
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
    overview: null,
    tagline: null,
    localized_locale: "en",
    ...overrides,
  };
}

function person(overrides: Partial<PersonSummary> = {}): PersonSummary {
  return {
    id: "p1",
    slug: "christopher-nolan",
    name: "Christopher Nolan",
    original_name: "Christopher Nolan",
    localized_locale: "en",
    known_for_department: "Directing",
    profile_url: null,
    popularity: 90,
    ...overrides,
  };
}

function personPage(items: PersonSummary[]): PersonPage {
  return { items, next_cursor: null };
}

function submitButton(): HTMLElement {
  const buttons = screen.getAllByRole("button", { name: en.search.submit });
  const button = buttons[0];
  if (!button) {
    throw new Error("Search submit button not found");
  }
  return button;
}

describe("SearchExperience", () => {
  beforeEach(() => {
    router.push.mockReset();
    router.searchParams = new URLSearchParams();
    hooks.useTitleResults.mockReset();
    hooks.usePeopleResults.mockReset();
    hooks.useGenres.mockReset();
    hooks.useTitleResults.mockReturnValue(infinite([titlePage([])]));
    hooks.usePeopleResults.mockReturnValue(infinite([personPage([])]));
    hooks.useGenres.mockReturnValue({
      data: {
        items: [{ id: "g1", slug: "sci-fi", name: "Sci-Fi", localized_locale: "en" }],
        next_cursor: null,
      },
      isError: false,
      refetch: vi.fn(),
    });
  });

  it("browses the catalog with no query and shows the honest empty-catalog copy", () => {
    render(<SearchExperience locale="en" messages={messages} />);

    expect(
      screen.getByRole("heading", { level: 1, name: en.search.heading }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { level: 2, name: en.search.results.browseHeading }),
    ).toBeInTheDocument();
    const empty = screen.getByTestId("search-empty");
    expect(within(empty).getByText(en.search.results.emptyQueryTitle)).toBeInTheDocument();
    expect(within(empty).getByText(en.search.results.emptyQueryDescription)).toBeInTheDocument();
    // The empty state itself offers no reset action when no criteria are active.
    expect(
      within(empty).queryByRole("button", { name: en.search.results.resetAction }),
    ).not.toBeInTheDocument();

    expect(hooks.useTitleResults).toHaveBeenCalledWith(
      "en",
      expect.objectContaining({ mode: "titles", q: "", sort: "popularity" }),
      true,
    );
    expect(hooks.usePeopleResults).toHaveBeenCalledWith(
      "en",
      expect.anything(),
      false,
    );
  });

  it("shows criteria-specific empty copy and resets back to the bare search URL", async () => {
    router.searchParams = new URLSearchParams("q=matrix");
    render(<SearchExperience locale="en" messages={messages} />);

    const empty = screen.getByTestId("search-empty");
    expect(within(empty).getByText(en.search.results.emptyTitle)).toBeInTheDocument();
    expect(within(empty).getByText(en.search.results.emptyDescription)).toBeInTheDocument();

    const resetButtons = screen.getAllByRole("button", {
      name: en.search.results.resetAction,
    });
    expect(resetButtons.length).toBeGreaterThan(0);
    await userEvent.setup().click(resetButtons[0]!);

    expect(router.push).toHaveBeenCalledWith("/en/search", { scroll: false });
  });

  it("renders title cards, load-more, and next-page errors", async () => {
    const fetchNextPage = vi.fn();
    hooks.useTitleResults.mockReturnValue(
      infinite([titlePage([title()], "next-cursor")], {
        hasNextPage: true,
      }),
    );
    router.searchParams = new URLSearchParams("q=matrix");
    const user = userEvent.setup();

    const view = render(<SearchExperience locale="en" messages={messages} />);

    const card = screen.getByTestId("title-card");
    expect(within(card).getByRole("link", { name: /The Matrix/ })).toHaveAttribute(
      "href",
      "/en/titles/the-matrix",
    );

    // Swap in the next-page handler before clicking so the mocked function is used.
    hooks.useTitleResults.mockReturnValue(
      infinite([titlePage([title()], "next-cursor")], {
        hasNextPage: true,
        fetchNextPage,
      }),
    );
    view.rerender(<SearchExperience locale="en" messages={messages} />);
    await user.click(
      screen.getByRole("button", { name: en.search.results.loadMore }),
    );
    expect(fetchNextPage).toHaveBeenCalledTimes(1);

    hooks.useTitleResults.mockReturnValue(
      infinite([titlePage([title()], "next-cursor")], {
        hasNextPage: true,
        isFetchNextPageError: true,
      }),
    );
    view.rerender(<SearchExperience locale="en" messages={messages} />);
    expect(screen.getByTestId("catalog-next-page-error")).toBeInTheDocument();
    expect(screen.getByTestId("title-card")).toBeInTheDocument();
  });

  it("shows the load-error alert with retry when results fail", async () => {
    const refetch = vi.fn();
    hooks.useTitleResults.mockReturnValue(
      infinite(undefined, { isPending: false, isError: true, refetch }),
    );

    render(<SearchExperience locale="en" messages={messages} />);

    const alert = screen.getByTestId("catalog-error");
    expect(within(alert).getByText(en.search.results.errorTitle)).toBeInTheDocument();
    await userEvent.setup().click(within(alert).getByRole("button", { name: en.common.retry }));
    expect(refetch).toHaveBeenCalledTimes(1);
  });

  it("blocks navigation and explains invalid filters submitted from the form", async () => {
    const user = userEvent.setup();
    render(<SearchExperience locale="en" messages={messages} />);

    await user.type(screen.getByLabelText(en.search.filters.yearFrom), "2020");
    await user.type(screen.getByLabelText(en.search.filters.yearTo), "2010");
    await user.click(submitButton());

    const alert = screen.getByTestId("search-invalid-filters");
    expect(within(alert).getByText(en.search.results.invalidYearRange)).toBeInTheDocument();
    expect(router.push).not.toHaveBeenCalled();
    // Invalid form values are not sent to the server for the current URL either.
    expect(hooks.useTitleResults).toHaveBeenLastCalledWith(
      "en",
      expect.objectContaining({ yearFrom: "", yearTo: "" }),
      true,
    );
  });

  it("pushes URL-synced state on a valid submit, defaulting query sort to relevance", async () => {
    const user = userEvent.setup();
    render(<SearchExperience locale="en" messages={messages} />);

    await user.type(screen.getByLabelText(en.search.queryLabel), "matrix");
    await user.selectOptions(screen.getByLabelText(en.search.filters.kind), "movie");
    await user.click(submitButton());

    expect(router.push).toHaveBeenCalledWith(
      "/en/search?q=matrix&kind=movie",
      { scroll: false },
    );
  });

  it("clears the query and reverts the sort to popularity in the URL", async () => {
    router.searchParams = new URLSearchParams("q=matrix&sort=rating");
    const user = userEvent.setup();
    render(<SearchExperience locale="en" messages={messages} />);

    await user.click(screen.getByRole("button", { name: en.search.clear }));

    expect(router.push).toHaveBeenCalledWith("/en/search", { scroll: false });
  });

  it("does not query or render results when the URL carries invalid filters", () => {
    router.searchParams = new URLSearchParams("year_from=2020&year_to=2010");

    render(<SearchExperience locale="en" messages={messages} />);

    const alert = screen.getByTestId("search-invalid-filters");
    expect(within(alert).getByText(en.search.results.invalidYearRange)).toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { level: 2, name: en.search.results.browseHeading }),
    ).not.toBeInTheDocument();
    expect(hooks.useTitleResults).toHaveBeenCalledWith(
      "en",
      expect.objectContaining({ yearFrom: "2020", yearTo: "2010" }),
      false,
    );
  });

  it("shows people mode guidance when no query is present", () => {
    router.searchParams = new URLSearchParams("type=people");

    render(<SearchExperience locale="en" messages={messages} />);

    expect(screen.getByTestId("people-query-empty")).toBeInTheDocument();
    expect(screen.getByLabelText(en.search.queryLabel)).toHaveValue("");
    expect(screen.queryByLabelText(en.search.filters.kind)).not.toBeInTheDocument();
    expect(hooks.useTitleResults).toHaveBeenCalledWith("en", expect.anything(), false);
    expect(hooks.usePeopleResults).toHaveBeenCalledWith("en", expect.anything(), false);
  });

  it("renders person results and people-empty states", () => {
    router.searchParams = new URLSearchParams("type=people&q=nolan");
    hooks.usePeopleResults.mockReturnValue(infinite([personPage([person()])]));

    const view = render(<SearchExperience locale="en" messages={messages} />);

    expect(screen.getByRole("link", { name: /Christopher Nolan/ })).toHaveAttribute(
      "href",
      "/en/people/christopher-nolan",
    );
    expect(hooks.usePeopleResults).toHaveBeenCalledWith("en", expect.objectContaining({ mode: "people", q: "nolan" }), true);

    hooks.usePeopleResults.mockReturnValue(infinite([personPage([])]));
    view.rerender(<SearchExperience locale="en" messages={messages} />);
    expect(screen.getByTestId("people-empty")).toBeInTheDocument();
    expect(screen.getByText(en.search.results.peopleEmptyTitle)).toBeInTheDocument();
  });

  it("switches to people scope and pushes the mode into the URL", async () => {
    const user = userEvent.setup();
    render(<SearchExperience locale="en" messages={messages} />);

    await user.click(
      screen.getByRole("radio", { name: en.search.tabs.people }),
    );

    expect(router.push).toHaveBeenCalledWith("/en/search?type=people", {
      scroll: false,
    });
  });

  it("shows genre load errors with a retry control", async () => {
    const refetch = vi.fn();
    hooks.useGenres.mockReturnValue({
      data: undefined,
      isError: true,
      refetch,
    });

    render(<SearchExperience locale="en" messages={messages} />);

    expect(screen.getByText(en.search.filters.genresError)).toBeInTheDocument();
    await userEvent
      .setup()
      .click(screen.getByRole("button", { name: en.common.retry }));
    expect(refetch).toHaveBeenCalledTimes(1);
  });
});
