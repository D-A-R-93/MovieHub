import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { SiteHeader } from "@/components/layout/site-header";
import { getMessages } from "@/i18n/config";

const navigation = vi.hoisted(() => ({
  pathname: "/en",
  searchParams: new URLSearchParams(),
}));

vi.mock("next/navigation", () => ({
  usePathname: () => navigation.pathname,
  useSearchParams: () => navigation.searchParams,
}));

describe("SiteHeader", () => {
  beforeEach(() => {
    navigation.pathname = "/en";
    navigation.searchParams = new URLSearchParams();
  });

  it("marks the current section and renders labeled primary navigation", () => {
    render(<SiteHeader locale="en" messages={getMessages("en")} />);

    const navs = screen.getAllByRole("navigation", { name: "Primary navigation" });
    expect(navs).toHaveLength(2);
    const links = screen.getAllByRole("link", { name: "Home" });
    expect(links.every((link) => link.getAttribute("aria-current") === "page")).toBe(true);
    expect(screen.getAllByRole("link", { name: "Movies" })[0]).toHaveAttribute(
      "href",
      "/en/search?kind=movie",
    );
    expect(screen.getAllByRole("link", { name: "TV series" })[0]).toHaveAttribute(
      "href",
      "/en/search?kind=tv_show",
    );
  });

  it("treats title and person detail pages as part of Explore", () => {
    navigation.pathname = "/en/titles/the-matrix";
    render(<SiteHeader locale="en" messages={getMessages("en")} />);

    const explore = screen.getAllByRole("link", { name: "Explore" });
    expect(explore.every((link) => link.getAttribute("aria-current") === "page")).toBe(true);
    expect(screen.getAllByRole("link", { name: "Home" })[0]).not.toHaveAttribute(
      "aria-current",
    );
  });

  it("links to the alternate locale while preserving the path and query", () => {
    navigation.pathname = "/en/search";
    navigation.searchParams = new URLSearchParams("q=matrix&kind=movie");
    render(<SiteHeader locale="en" messages={getMessages("en")} />);

    const switcher = screen.getByRole("link", {
      name: getMessages("en").nav.localeSwitchAria,
    });
    expect(switcher).toHaveAttribute("href", "/fa/search?q=matrix&kind=movie");
    expect(switcher).toHaveAttribute("hreflang", "fa");
    expect(switcher).toHaveAttribute("lang", "fa");
    expect(switcher).toHaveAttribute("dir", "rtl");
    expect(switcher).toHaveTextContent(getMessages("en").localeSwitchLabel);
  });

  it("switches back to English from Persian with LTR metadata", () => {
    navigation.pathname = "/fa/titles/matrix";
    render(<SiteHeader locale="fa" messages={getMessages("fa")} />);

    const switcher = screen.getByRole("link", {
      name: getMessages("fa").nav.localeSwitchAria,
    });
    expect(switcher).toHaveAttribute("href", "/en/titles/matrix");
    expect(switcher).toHaveAttribute("lang", "en");
    expect(switcher).toHaveAttribute("dir", "ltr");
  });
});
