import { describe, expect, it } from "vitest";

import {
  localeSwitchPath,
  personPath,
  searchPath,
  statusPath,
  titlePath,
} from "@/lib/routes";

describe("route helpers", () => {
  it("builds encoded detail paths", () => {
    expect(titlePath("fa", "the matrix")).toBe("/fa/titles/the%20matrix");
    expect(personPath("en", "person-1")).toBe("/en/people/person-1");
    expect(statusPath("fa")).toBe("/fa/status");
  });

  it("builds search paths while skipping empty parameters", () => {
    expect(searchPath("en")).toBe("/en/search");
    expect(
      searchPath("fa", {
        q: "ماتریکس",
        kind: "movie",
        genre: "",
        year_from: null,
        sort: undefined,
        min_rating: 7,
      }),
    ).toBe(
      "/fa/search?q=%D9%85%D8%A7%D8%AA%D8%B1%DB%8C%DA%A9%D8%B3&kind=movie&min_rating=7",
    );
  });

  it("switches the locale segment and preserves the rest of the path", () => {
    expect(localeSwitchPath("/en/search", "fa")).toBe("/fa/search");
    expect(localeSwitchPath("/fa/titles/matrix", "en")).toBe("/en/titles/matrix");
    expect(localeSwitchPath("/", "fa")).toBe("/fa");
    expect(localeSwitchPath("/unknown", "fa")).toBe("/fa");
  });
});
