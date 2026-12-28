import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { TitleCard } from "@/components/catalog/title-card";
import { MediaImage } from "@/components/catalog/media-image";
import { getMessages } from "@/i18n/config";
import type { TitleSummary } from "@/lib/api/schemas";

const en = getMessages("en");

function makeTitle(overrides: Partial<TitleSummary> = {}): TitleSummary {
  return {
    id: "title-1",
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
    overview: "A hacker learns the truth.",
    tagline: null,
    localized_locale: "en",
    ...overrides,
  };
}

describe("TitleCard", () => {
  it("links to the localized title page and shows year, kind, and rating", () => {
    render(
      <TitleCard title={makeTitle()} locale="en" common={en.common} />,
    );

    const link = screen.getByRole("link", { name: /The Matrix/ });
    expect(link).toHaveAttribute("href", "/en/titles/the-matrix");
    expect(screen.getByText("1999")).toBeInTheDocument();
    expect(screen.getByText("Movie")).toBeInTheDocument();
    expect(screen.getByText("8.2")).toBeInTheDocument();
    expect(screen.getByText(/Rating:/)).toBeInTheDocument();
  });

  it("hides the rating when there are no votes and falls back to the id in the URL", () => {
    render(
      <TitleCard
        title={makeTitle({ kind: "tv_show", slug: "", vote_count: 0, vote_average: 0 })}
        locale="en"
        common={en.common}
      />,
    );

    expect(screen.getByRole("link")).toHaveAttribute("href", "/en/titles/title-1");
    expect(screen.getByText("TV series")).toBeInTheDocument();
    expect(screen.queryByText(/Rating:/)).not.toBeInTheDocument();
  });

  it("renders Persian labels for the Persian locale", () => {
    const fa = getMessages("fa");
    render(<TitleCard title={makeTitle()} locale="fa" common={fa.common} />);

    expect(screen.getByRole("link")).toHaveAttribute("href", "/fa/titles/the-matrix");
    expect(screen.getByText(fa.common.movie)).toBeInTheDocument();
  });
});

describe("MediaImage", () => {
  it("uses an image for allowed TMDB URLs", () => {
    render(
      <MediaImage
        src="https://image.tmdb.org/t/p/w500/poster.jpg"
        alt="Poster"
        sizes="200px"
      />,
    );

    const image = screen.getByRole("img", { name: "Poster" });
    expect(image.tagName).toBe("IMG");
    expect(image).toHaveAttribute("src", "https://image.tmdb.org/t/p/w500/poster.jpg");
  });

  it("renders an icon placeholder for untrusted or missing URLs", () => {
    render(
      <MediaImage
        src="https://evil.example/poster.jpg"
        alt="Poster"
        sizes="200px"
      />,
    );

    const placeholder = screen.getByRole("img", { name: "Poster" });
    expect(placeholder.tagName).toBe("DIV");
    expect(placeholder.querySelector("img")).toBeNull();
  });
});
