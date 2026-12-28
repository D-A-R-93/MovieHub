import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { HomeExperience } from "@/components/home/home-experience";
import { getMessages } from "@/i18n/config";
import type { TitlePage, TitleSummary } from "@/lib/api/schemas";

const rails = vi.hoisted(() => ({
  useTitleRail: vi.fn(),
}));

vi.mock("@/lib/api/hooks", () => ({
  useTitleRail: rails.useTitleRail,
}));

type RailState = {
  isPending: boolean;
  isSuccess: boolean;
  isError: boolean;
  data: TitlePage | undefined;
  refetch: ReturnType<typeof vi.fn>;
};

function rail(overrides: Partial<RailState> = {}): RailState {
  return {
    isPending: false,
    isSuccess: true,
    isError: false,
    data: { items: [], next_cursor: null },
    refetch: vi.fn(),
    ...overrides,
  };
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

const en = getMessages("en");
const messages = { common: en.common, home: en.home };

describe("HomeExperience", () => {
  beforeEach(() => {
    rails.useTitleRail.mockReset();
  });

  it("renders the hero, quick search form, and catalog CTAs", () => {
    rails.useTitleRail.mockReturnValue(rail({ isPending: true, isSuccess: false }));

    render(<HomeExperience locale="en" messages={messages} />);

    expect(
      screen.getByRole("heading", { level: 1, name: en.home.heading }),
    ).toBeInTheDocument();
    const search = screen.getByRole("search");
    expect(search).toHaveAttribute("action", "/en/search");
    expect(search).toHaveAttribute("method", "get");
    expect(within(search).getByRole("searchbox", { name: en.home.searchLabel })).toHaveAttribute(
      "name",
      "q",
    );
    expect(screen.getByRole("link", { name: en.home.browseMovies })).toHaveAttribute(
      "href",
      "/en/search?kind=movie",
    );
    expect(screen.getByRole("link", { name: en.home.browseTvShows })).toHaveAttribute(
      "href",
      "/en/search?kind=tv_show",
    );
    expect(screen.getByTestId("rail-popular-movies")).toBeInTheDocument();
    expect(screen.getByTestId("rail-top-rated-tv")).toBeInTheDocument();
  });

  it("shows an honest catalog-empty state instead of fake rails when every rail is empty", () => {
    rails.useTitleRail.mockReturnValue(rail());

    render(<HomeExperience locale="en" messages={messages} />);

    const empty = screen.getByTestId("catalog-empty");
    expect(within(empty).getByText(en.home.emptyTitle)).toBeInTheDocument();
    expect(within(empty).getByText(en.home.emptyDescription)).toBeInTheDocument();
    expect(screen.queryByTestId("rail-popular-movies")).not.toBeInTheDocument();
    expect(screen.queryByTestId("title-card")).not.toBeInTheDocument();
  });

  it("renders title cards for populated rails", () => {
    rails.useTitleRail
      .mockReturnValueOnce(rail({ data: { items: [title()], next_cursor: null } }))
      .mockReturnValue(rail());

    render(<HomeExperience locale="en" messages={messages} />);

    const moviesRail = screen.getByTestId("rail-popular-movies");
    expect(within(moviesRail).getByRole("link", { name: /The Matrix/ })).toHaveAttribute(
      "href",
      "/en/titles/the-matrix",
    );
    expect(within(moviesRail).getByRole("link", { name: en.common.viewAll })).toHaveAttribute(
      "href",
      "/en/search?kind=movie",
    );
    expect(screen.queryByTestId("catalog-empty")).not.toBeInTheDocument();
    // Other empty rails keep their own honest empty message.
    expect(
      within(screen.getByTestId("rail-popular-tv")).getByText(en.home.railEmpty),
    ).toBeInTheDocument();
  });

  it("shows a per-rail error with working retry instead of hiding the failure", async () => {
    const refetch = vi.fn();
    rails.useTitleRail
      .mockReturnValueOnce(
        rail({ isSuccess: false, isError: true, data: undefined, refetch }),
      )
      .mockReturnValue(rail());

    render(<HomeExperience locale="en" messages={messages} />);

    const moviesRail = screen.getByTestId("rail-popular-movies");
    expect(within(moviesRail).getByText(en.home.railError)).toBeInTheDocument();

    await userEvent.setup().click(
      within(moviesRail).getByRole("button", { name: en.common.retry }),
    );
    expect(refetch).toHaveBeenCalledTimes(1);
  });

  it("requests the four rails for the active locale", () => {
    rails.useTitleRail.mockReturnValue(rail());

    render(<HomeExperience locale="fa" messages={messages} />);

    expect(rails.useTitleRail).toHaveBeenCalledWith("fa", "movie", "popularity");
    expect(rails.useTitleRail).toHaveBeenCalledWith("fa", "tv_show", "popularity");
    expect(rails.useTitleRail).toHaveBeenCalledWith("fa", "movie", "rating");
    expect(rails.useTitleRail).toHaveBeenCalledWith("fa", "tv_show", "rating");
  });
});
