import { describe, expect, it } from "vitest";

import {
  describeSearchRequest,
  effectiveTitleSort,
  hasTitleCriteria,
  parseSearchParams,
  serializeSearchState,
  validateSearchState,
} from "@/lib/search-params";

describe("parseSearchParams", () => {
  it("defaults to an unfiltered titles view sorted by popularity", () => {
    const state = parseSearchParams(new URLSearchParams(""));
    expect(state).toEqual({
      mode: "titles",
      q: "",
      kind: "",
      genre: "",
      yearFrom: "",
      yearTo: "",
      minRating: "",
      language: "",
      sort: "popularity",
    });
  });

  it("parses valid filters and defaults query sort to relevance", () => {
    const state = parseSearchParams(
      new URLSearchParams(
        "q=%20matrix%20&kind=movie&genre=sci-fi&year_from=1999&year_to=2003&min_rating=7.50&language=EN",
      ),
    );
    expect(state).toMatchObject({
      mode: "titles",
      q: "matrix",
      kind: "movie",
      genre: "sci-fi",
      yearFrom: "1999",
      yearTo: "2003",
      minRating: "7.5",
      language: "EN",
      sort: "relevance",
    });
  });

  it("ignores invalid kinds and impossible sort defaults", () => {
    const state = parseSearchParams(
      new URLSearchParams("kind=book&sort=relevance&q="),
    );
    expect(state.kind).toBe("");
    expect(state.sort).toBe("popularity");
  });

  it("preserves invalid filter values so validation can report them", () => {
    const state = parseSearchParams(
      new URLSearchParams("year_from=1800&min_rating=eleven&language=12"),
    );
    expect(state.yearFrom).toBe("1800");
    expect(state.minRating).toBe("eleven");
    expect(state.language).toBe("12");
    expect(validateSearchState(state)).toEqual([
      "year_from",
      "language",
      "rating",
    ]);
  });

  it("drops title filters in people mode", () => {
    const state = parseSearchParams(
      new URLSearchParams("type=people&q=nolan&kind=movie&genre=drama&sort=rating"),
    );
    expect(state).toEqual({
      mode: "people",
      q: "nolan",
      kind: "",
      genre: "",
      yearFrom: "",
      yearTo: "",
      minRating: "",
      language: "",
      sort: "relevance",
    });
  });

  it("caps the query length at 200 characters", () => {
    const state = parseSearchParams(new URLSearchParams({ q: "x".repeat(250) }));
    expect(state.q).toHaveLength(200);
  });
});

describe("serializeSearchState", () => {
  it("round-trips a filtered query", () => {
    const state = parseSearchParams(
      new URLSearchParams(
        "q=matrix&kind=movie&genre=sci-fi&year_from=1999&year_to=2003&min_rating=7.5&language=EN&sort=rating",
      ),
    );
    expect(serializeSearchState(state)).toBe(
      "q=matrix&kind=movie&genre=sci-fi&year_from=1999&year_to=2003&min_rating=7.5&language=en&sort=rating",
    );
  });

  it("omits default sort values and irrelevant filters", () => {
    const base = parseSearchParams(new URLSearchParams(""));
    expect(serializeSearchState(base)).toBe("");
    expect(serializeSearchState({ ...base, q: "dune", sort: "relevance" })).toBe(
      "q=dune",
    );
    expect(serializeSearchState({ ...base, q: "dune" })).toBe(
      "q=dune&sort=popularity",
    );
    expect(
      serializeSearchState({ ...base, mode: "people", q: "nolan", genre: "drama" }),
    ).toBe("type=people&q=nolan");
  });
});

describe("validateSearchState", () => {
  const base = parseSearchParams(new URLSearchParams(""));

  it("accepts valid values and boundary years", () => {
    expect(
      validateSearchState({
        ...base,
        yearFrom: "1870",
        yearTo: "2100",
        minRating: "10",
        language: "fa",
      }),
    ).toEqual([]);
  });

  it("reports reversed and out-of-range years", () => {
    expect(
      validateSearchState({ ...base, yearFrom: "2020", yearTo: "2010" }),
    ).toEqual(["year_range"]);
    expect(
      validateSearchState({ ...base, yearFrom: "2101", yearTo: "1800" }),
    ).toEqual(["year_from", "year_to"]);
  });

  it("validates language and rating codes", () => {
    expect(validateSearchState({ ...base, language: "english" })).toEqual([]);
    expect(validateSearchState({ ...base, language: "e" })).toEqual(["language"]);
    expect(validateSearchState({ ...base, language: "en-US" })).toEqual(["language"]);
    expect(validateSearchState({ ...base, minRating: "10.5" })).toEqual(["rating"]);
    expect(validateSearchState({ ...base, minRating: "-1" })).toEqual(["rating"]);
  });

  it("ignores title filters in people mode", () => {
    expect(
      validateSearchState({
        ...base,
        mode: "people",
        q: "nolan",
        yearFrom: "9999",
        sort: "relevance",
      }),
    ).toEqual([]);
  });
});

describe("request description helpers", () => {
  const base = parseSearchParams(new URLSearchParams(""));

  it("uses /titles for browsing and /search only when a query exists", () => {
    const browse = describeSearchRequest(base, "en");
    expect(browse).toMatchObject({ scope: "titles", path: "/titles" });
    expect(browse?.params).toMatchObject({
      locale: "en",
      limit: 20,
      sort: "popularity",
    });
    expect(browse?.params).not.toHaveProperty("q");
    expect(browse?.params).not.toHaveProperty("cursor");

    const search = describeSearchRequest(
      parseSearchParams(new URLSearchParams("q=matrix")),
      "fa",
    );
    expect(search).toMatchObject({ scope: "titles", path: "/search" });
    expect(search?.params).toMatchObject({
      q: "matrix",
      locale: "fa",
      sort: "relevance",
      limit: 20,
    });
  });

  it("normalizes filter values and never sends relevance while browsing", () => {
    const request = describeSearchRequest(
      {
        ...base,
        genre: " sci-fi ",
        language: " EN ",
        yearFrom: "1999",
        minRating: "7",
        sort: "relevance",
      },
      "en",
    );
    expect(request?.params).toMatchObject({
      genre: "sci-fi",
      language: "en",
      year_from: "1999",
      min_rating: "7",
      sort: "popularity",
    });
    expect(effectiveTitleSort({ ...base, sort: "relevance" })).toBe("popularity");
  });

  it("requires a query for people search", () => {
    expect(
      describeSearchRequest({ ...base, mode: "people", q: "  ", sort: "relevance" }, "en"),
    ).toBeNull();

    expect(
      describeSearchRequest(
        { ...base, mode: "people", q: "nolan", kind: "movie", sort: "relevance" },
        "en",
      ),
    ).toEqual({
      scope: "people",
      path: "/search/people",
      params: { q: "nolan", locale: "en", limit: 20 },
    });
  });

  it("detects whether title criteria are active", () => {
    expect(hasTitleCriteria(base)).toBe(false);
    expect(hasTitleCriteria({ ...base, sort: "rating" })).toBe(false);
    expect(hasTitleCriteria({ ...base, genre: "drama" })).toBe(true);
    expect(hasTitleCriteria({ ...base, q: "dune" })).toBe(true);
  });
});
