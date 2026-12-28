import { describe, expect, it } from "vitest";

import {
  formatDate,
  formatNumber,
  formatRating,
  formatRuntime,
  formatVoteCount,
  formatYear,
  interpolate,
} from "@/lib/format";

describe("formatNumber", () => {
  it("formats with Persian and English digits", () => {
    expect(formatNumber(1234, "en")).toBe("1,234");
    expect(formatNumber(1234, "fa")).toBe(
      new Intl.NumberFormat("fa-IR").format(1234),
    );
  });

  it("returns a placeholder for non-finite values", () => {
    expect(formatNumber(Number.NaN, "en")).toBe("—");
    expect(formatNumber(Number.POSITIVE_INFINITY, "fa")).toBe("—");
  });
});

describe("formatRating / formatVoteCount", () => {
  it("keeps one decimal place for ratings", () => {
    expect(formatRating(8.756, "en")).toBe("8.8");
    expect(formatRating(8.756, "fa")).toBe(
      new Intl.NumberFormat("fa-IR", {
        minimumFractionDigits: 1,
        maximumFractionDigits: 1,
      }).format(8.756),
    );
  });

  it("formats vote counts without decimals", () => {
    expect(formatVoteCount(12345.6, "en")).toBe("12,346");
    expect(formatVoteCount(12345.6, "fa")).toBe(
      new Intl.NumberFormat("fa-IR", { maximumFractionDigits: 0 }).format(12345.6),
    );
  });
});

describe("formatYear / formatDate", () => {
  it("extracts and localizes the year", () => {
    expect(formatYear("1999-10-15", "en")).toBe("1999");
    expect(formatYear("1999-10-15", "fa")).toBe(
      new Intl.NumberFormat("fa-IR", { useGrouping: false }).format(1999),
    );
    expect(formatYear(null, "en")).toBeNull();
    expect(formatYear("", "fa")).toBeNull();
    expect(formatYear("not-a-date", "en")).toBeNull();
  });

  it("formats dates in UTC without timezone drift", () => {
    const expectedEn = new Intl.DateTimeFormat("en-US", {
      year: "numeric",
      month: "long",
      day: "numeric",
      timeZone: "UTC",
    }).format(new Date("1999-10-15T00:00:00Z"));
    expect(formatDate("1999-10-15", "en")).toBe(expectedEn);
    expect(formatDate("1999-10-15", "fa")).toContain(
      new Intl.NumberFormat("fa-IR", { useGrouping: false }).format(1999),
    );
    expect(formatDate("1999-13-45", "en")).toBeNull();
    expect(formatDate(null, "en")).toBeNull();
  });
});

describe("interpolate", () => {
  it("replaces known placeholders and leaves unknown ones intact", () => {
    expect(interpolate("Season {number} · {missing}", { number: "3" })).toBe(
      "Season 3 · {missing}",
    );
    expect(interpolate("Episode {number} / {number}", { number: 2 })).toBe(
      "Episode 2 / 2",
    );
  });
});

describe("formatRuntime", () => {
  it("localizes runtime minutes and skips missing values", () => {
    expect(formatRuntime(140, "en", "{minutes} min")).toBe("140 min");
    expect(formatRuntime(140, "fa", "{minutes} دقیقه")).toBe(
      `${new Intl.NumberFormat("fa-IR").format(140)} دقیقه`,
    );
    expect(formatRuntime(null, "en", "{minutes} min")).toBeNull();
    expect(formatRuntime(0, "en", "{minutes} min")).toBeNull();
  });
});
