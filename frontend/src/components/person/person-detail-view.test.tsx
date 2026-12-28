import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { PersonDetailView } from "@/components/person/person-detail-view";
import { getMessages } from "@/i18n/config";
import { ApiError } from "@/lib/api/client";
import type { PersonCreditItem, PersonDetail } from "@/lib/api/schemas";

const hooks = vi.hoisted(() => ({
  usePersonDetail: vi.fn(),
  usePersonCredits: vi.fn(),
}));

vi.mock("@/lib/api/hooks", () => hooks);

const en = getMessages("en");
const messages = { common: en.common, person: en.person };

function personDetail(overrides: Partial<PersonDetail> = {}): PersonDetail {
  return {
    id: "p1",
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

function credit(overrides: Partial<PersonCreditItem> = {}): PersonCreditItem {
  return {
    id: "c1",
    credit_type: "crew",
    character_name: null,
    job: "Director",
    department: "Directing",
    billing_order: null,
    title: {
      id: "t1",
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

function creditQuery(
  items: PersonCreditItem[],
  overrides: Record<string, unknown> = {},
) {
  return {
    data: { pages: [{ items, next_cursor: null }], pageParams: [null] },
    isPending: false,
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

describe("PersonDetailView", () => {
  beforeEach(() => {
    hooks.usePersonDetail.mockReset();
    hooks.usePersonCredits.mockReset();
    hooks.usePersonCredits.mockReturnValue(creditQuery([]));
  });

  it("shows a loading state while the person is pending", () => {
    hooks.usePersonDetail.mockReturnValue({ isPending: true, isError: false });

    render(
      <PersonDetailView locale="en" identifier="christopher-nolan" messages={messages} />,
    );

    const loading = screen.getByTestId("person-loading");
    expect(within(loading).getByRole("status")).toHaveTextContent(en.person.loadingLabel);
  });

  it("renders biography, details, and credits with roles and title links", () => {
    hooks.usePersonDetail.mockReturnValue({
      data: personDetail(),
      isPending: false,
      isError: false,
      refetch: vi.fn(),
    });
    hooks.usePersonCredits.mockReturnValue(
      creditQuery([
        credit(),
        credit({
          id: "c2",
          credit_type: "cast",
          character_name: "Himself",
          job: null,
          department: null,
          title: {
            id: "t2",
            kind: "tv_show",
            slug: "the-oscars",
            title: "The Oscars",
            localized_locale: "en",
            poster_url: null,
            first_release_date: null,
          },
        }),
      ]),
    );

    render(
      <PersonDetailView locale="en" identifier="christopher-nolan" messages={messages} />,
    );

    expect(screen.getByTestId("person-detail")).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { level: 1, name: "Christopher Nolan" }),
    ).toBeInTheDocument();
    expect(screen.getByText(personDetail().biography!)).toBeInTheDocument();
    expect(screen.getByText("London, England")).toBeInTheDocument();
    // Department appears in both the header line and the details card.
    expect(screen.getAllByText("Directing")).toHaveLength(2);

    const cards = screen.getAllByTestId("person-credit-card");
    expect(cards).toHaveLength(2);

    const inception = cards[0]!;
    expect(within(inception).getByRole("link")).toHaveAttribute(
      "href",
      "/en/titles/inception",
    );
    expect(within(inception).getByText("Inception")).toBeInTheDocument();
    expect(within(inception).getByText("2010")).toBeInTheDocument();
    expect(within(inception).getByText("Director · Directing")).toBeInTheDocument();

    const oscars = cards[1]!;
    expect(within(oscars).getByRole("link")).toHaveAttribute(
      "href",
      "/en/titles/the-oscars",
    );
    expect(within(oscars).getByText("TV series")).toBeInTheDocument();
    expect(within(oscars).getByText("Himself")).toBeInTheDocument();
  });

  it("falls back to the no-biography copy and no-credits copy", () => {
    hooks.usePersonDetail.mockReturnValue({
      data: personDetail({ biography: null, birthday: null, place_of_birth: null }),
      isPending: false,
      isError: false,
      refetch: vi.fn(),
    });

    render(
      <PersonDetailView locale="en" identifier="christopher-nolan" messages={messages} />,
    );

    expect(screen.getByText(en.person.noBiography)).toBeInTheDocument();
    expect(screen.getByText(en.person.noCredits)).toBeInTheDocument();
  });

  it("paginates credits and surfaces next-page failures", async () => {
    hooks.usePersonDetail.mockReturnValue({
      data: personDetail(),
      isPending: false,
      isError: false,
      refetch: vi.fn(),
    });
    const fetchNextPage = vi.fn();
    hooks.usePersonCredits.mockReturnValue(
      creditQuery([credit()], { hasNextPage: true, fetchNextPage }),
    );
    const user = userEvent.setup();

    const view = render(
      <PersonDetailView locale="en" identifier="christopher-nolan" messages={messages} />,
    );

    await user.click(
      screen.getByRole("button", { name: en.person.loadMoreCredits }),
    );
    expect(fetchNextPage).toHaveBeenCalledTimes(1);

    hooks.usePersonCredits.mockReturnValue(
      creditQuery([credit()], {
        hasNextPage: true,
        isFetchNextPageError: true,
        fetchNextPage,
      }),
    );
    view.rerender(
      <PersonDetailView locale="en" identifier="christopher-nolan" messages={messages} />,
    );
    expect(screen.getByText(en.person.errorDescription)).toBeInTheDocument();
    expect(screen.getByTestId("person-credit-card")).toBeInTheDocument();
  });

  it("renders a not-found state for 404 responses", () => {
    hooks.usePersonDetail.mockReturnValue({
      isPending: false,
      isError: true,
      refetch: vi.fn(),
      error: new ApiError({ status: 404, code: "not_found", message: "missing" }),
    });

    render(<PersonDetailView locale="en" identifier="missing" messages={messages} />);

    const notFound = screen.getByTestId("person-not-found");
    expect(within(notFound).getByRole("heading", { level: 1 })).toHaveTextContent(
      en.person.notFoundTitle,
    );
  });

  it("renders an error state with retry for non-404 failures", async () => {
    const refetch = vi.fn();
    hooks.usePersonDetail.mockReturnValue({
      isPending: false,
      isError: true,
      isFetching: false,
      refetch,
      error: new ApiError({ status: 503, code: "unavailable", message: "down" }),
    });

    render(
      <PersonDetailView locale="en" identifier="christopher-nolan" messages={messages} />,
    );

    const error = screen.getByTestId("person-error");
    expect(within(error).getByRole("heading", { level: 1 })).toHaveTextContent(
      en.person.errorTitle,
    );
    await userEvent
      .setup()
      .click(within(error).getByRole("button", { name: en.common.retry }));
    expect(refetch).toHaveBeenCalledTimes(1);
  });
});
