import { describe, expect, it } from "vitest";

import {
  isAllowedTmdbImageUrl,
  safeExternalUrl,
  youtubeVideoUrl,
} from "@/lib/url";

describe("isAllowedTmdbImageUrl", () => {
  it("accepts TMDB image paths over HTTPS only", () => {
    expect(isAllowedTmdbImageUrl("https://image.tmdb.org/t/p/w500/poster.jpg")).toBe(
      true,
    );
    expect(isAllowedTmdbImageUrl("https://image.tmdb.org/t/p/original/backdrop.jpg")).toBe(
      true,
    );
  });

  it("rejects other hosts, protocols, and paths", () => {
    expect(isAllowedTmdbImageUrl("http://image.tmdb.org/t/p/w500/poster.jpg")).toBe(
      false,
    );
    expect(isAllowedTmdbImageUrl("https://evil.example/t/p/w500/poster.jpg")).toBe(
      false,
    );
    expect(isAllowedTmdbImageUrl("https://image.tmdb.org/other/poster.jpg")).toBe(
      false,
    );
    expect(isAllowedTmdbImageUrl("javascript:alert(1)")).toBe(false);
    expect(isAllowedTmdbImageUrl(null)).toBe(false);
    expect(isAllowedTmdbImageUrl("")).toBe(false);
  });
});

describe("safeExternalUrl", () => {
  it("allows only HTTP(S) URLs", () => {
    expect(safeExternalUrl("https://www.themoviedb.org/movie/1")).toBe(
      "https://www.themoviedb.org/movie/1",
    );
    expect(safeExternalUrl("http://example.com/rating")).toBe(
      "http://example.com/rating",
    );
    expect(safeExternalUrl("javascript:alert(1)")).toBeNull();
    expect(safeExternalUrl("data:text/html,hi")).toBeNull();
    expect(safeExternalUrl("not a url")).toBeNull();
    expect(safeExternalUrl(null)).toBeNull();
  });
});

describe("youtubeVideoUrl", () => {
  it("builds watch URLs only for valid YouTube identifiers", () => {
    expect(youtubeVideoUrl("YouTube", "abc_123-XYZ")).toBe(
      "https://www.youtube.com/watch?v=abc_123-XYZ",
    );
    expect(youtubeVideoUrl("youtube", "bad id")).toBeNull();
    expect(youtubeVideoUrl("vimeo", "abc123")).toBeNull();
    expect(youtubeVideoUrl("youtube", "abc&autoplay=1")).toBeNull();
  });
});
