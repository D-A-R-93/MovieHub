import type { Locale } from "@/i18n/config";
import type { QueryParams } from "@/lib/api/client";
import type { MediaKind } from "@/lib/api/schemas";

export const searchModes = ["titles", "people"] as const;
export type SearchMode = (typeof searchModes)[number];

export const searchTitleSorts = ["relevance", "popularity", "rating", "release_date"] as const;
export type SearchTitleSort = (typeof searchTitleSorts)[number];

export const MAX_QUERY_LENGTH = 200;
export const MIN_YEAR = 1870;
export const MAX_YEAR = 2100;
export const RESULTS_PAGE_SIZE = 20;

export type SearchState = {
  mode: SearchMode;
  q: string;
  kind: "" | MediaKind;
  genre: string;
  yearFrom: string;
  yearTo: string;
  minRating: string;
  language: string;
  sort: SearchTitleSort;
};

export type SearchValidationIssue =
  | "query"
  | "year_from"
  | "year_to"
  | "year_range"
  | "language"
  | "rating";

export type SearchRequestDescriptor =
  | {
      scope: "titles";
      path: "/search" | "/titles";
      params: QueryParams;
    }
  | {
      scope: "people";
      path: "/search/people";
      params: QueryParams;
    };

type ParamSource = { get(name: string): string | null };

function normalizeParam(value: string | null, maxLength = 80): string {
  return (value ?? "").trim().slice(0, maxLength);
}

function parseYear(value: string | null): string {
  return normalizeParam(value, 10);
}

function parseRating(value: string | null): string {
  const raw = normalizeParam(value, 10);
  if (!/^\d{1,2}(\.\d+)?$/.test(raw)) {
    return raw;
  }
  const numeric = Number(raw);
  if (!Number.isFinite(numeric) || numeric < 0 || numeric > 10) {
    return raw;
  }
  return String(numeric);
}

function parseKind(value: string | null): "" | MediaKind {
  return value === "movie" || value === "tv_show" ? value : "";
}

function parseSort(value: string | null, q: string): SearchTitleSort {
  if (value === "popularity" || value === "rating" || value === "release_date") {
    return value;
  }
  if (value === "relevance" && q !== "") {
    return "relevance";
  }
  return q !== "" ? "relevance" : "popularity";
}

export function effectiveTitleSort(state: SearchState): SearchTitleSort {
  if (state.mode === "people") {
    return "relevance";
  }
  if (state.sort === "relevance" && state.q.trim() === "") {
    return "popularity";
  }
  return state.sort;
}

export function parseSearchParams(params: ParamSource): SearchState {
  const mode: SearchMode = params.get("type") === "people" ? "people" : "titles";
  const q = normalizeParam(params.get("q"), MAX_QUERY_LENGTH);

  if (mode === "people") {
    return {
      mode,
      q,
      kind: "",
      genre: "",
      yearFrom: "",
      yearTo: "",
      minRating: "",
      language: "",
      sort: "relevance",
    };
  }

  return {
    mode,
    q,
    kind: parseKind(params.get("kind")),
    genre: normalizeParam(params.get("genre")),
    yearFrom: parseYear(params.get("year_from")),
    yearTo: parseYear(params.get("year_to")),
    minRating: parseRating(params.get("min_rating")),
    language: normalizeParam(params.get("language"), 20),
    sort: parseSort(params.get("sort"), q),
  };
}

export function serializeSearchState(state: SearchState): string {
  const params = new URLSearchParams();
  const q = state.q.trim();

  if (state.mode === "people") {
    params.set("type", "people");
    if (q !== "") {
      params.set("q", q);
    }
    return params.toString();
  }

  if (q !== "") {
    params.set("q", q);
  }
  if (state.kind !== "") {
    params.set("kind", state.kind);
  }
  const genre = state.genre.trim();
  if (genre !== "") {
    params.set("genre", genre);
  }
  const yearFrom = state.yearFrom.trim();
  if (yearFrom !== "") {
    params.set("year_from", yearFrom);
  }
  const yearTo = state.yearTo.trim();
  if (yearTo !== "") {
    params.set("year_to", yearTo);
  }
  const minRating = state.minRating.trim();
  if (minRating !== "") {
    params.set("min_rating", minRating);
  }
  const language = state.language.trim();
  if (language !== "") {
    params.set("language", language.toLowerCase());
  }

  const sort = effectiveTitleSort(state);
  const defaultSort: SearchTitleSort = q !== "" ? "relevance" : "popularity";
  if (sort !== defaultSort) {
    params.set("sort", sort);
  }

  return params.toString();
}

export function validateSearchState(state: SearchState): SearchValidationIssue[] {
  const issues: SearchValidationIssue[] = [];

  if (state.q.trim().length > MAX_QUERY_LENGTH) {
    issues.push("query");
  }

  if (state.mode === "people") {
    return issues;
  }

  const yearFrom = state.yearFrom.trim();
  const yearTo = state.yearTo.trim();
  const yearFromValid = /^\d{4}$/.test(yearFrom) && Number(yearFrom) >= MIN_YEAR && Number(yearFrom) <= MAX_YEAR;
  const yearToValid = /^\d{4}$/.test(yearTo) && Number(yearTo) >= MIN_YEAR && Number(yearTo) <= MAX_YEAR;

  if (yearFrom !== "" && !yearFromValid) {
    issues.push("year_from");
  }
  if (yearTo !== "" && !yearToValid) {
    issues.push("year_to");
  }
  if (yearFromValid && yearToValid && Number(yearFrom) > Number(yearTo)) {
    issues.push("year_range");
  }

  const language = state.language.trim();
  if (language !== "" && !/^[A-Za-z]{2,10}$/.test(language)) {
    issues.push("language");
  }

  const minRating = state.minRating.trim();
  if (minRating !== "") {
    const numeric = Number(minRating);
    if (
      !/^\d{1,2}(\.\d+)?$/.test(minRating) ||
      !Number.isFinite(numeric) ||
      numeric < 0 ||
      numeric > 10
    ) {
      issues.push("rating");
    }
  }

  return issues;
}

export function hasTitleCriteria(state: SearchState): boolean {
  return (
    state.q.trim() !== "" ||
    state.kind !== "" ||
    state.genre.trim() !== "" ||
    state.yearFrom.trim() !== "" ||
    state.yearTo.trim() !== "" ||
    state.minRating.trim() !== "" ||
    state.language.trim() !== ""
  );
}

export function describeSearchRequest(
  state: SearchState,
  locale: Locale,
): SearchRequestDescriptor | null {
  const q = state.q.trim();

  if (state.mode === "people") {
    if (q === "") {
      return null;
    }
    return {
      scope: "people",
      path: "/search/people",
      params: {
        q,
        locale,
        limit: RESULTS_PAGE_SIZE,
      },
    };
  }

  const shared: QueryParams = {
    locale,
    limit: RESULTS_PAGE_SIZE,
    kind: state.kind,
    genre: state.genre.trim(),
    year_from: state.yearFrom.trim(),
    year_to: state.yearTo.trim(),
    min_rating: state.minRating.trim(),
    language: state.language.trim().toLowerCase(),
  };

  if (q !== "") {
    return {
      scope: "titles",
      path: "/search",
      params: {
        ...shared,
        q,
        sort: effectiveTitleSort(state),
      },
    };
  }

  return {
    scope: "titles",
    path: "/titles",
    params: {
      ...shared,
      sort: effectiveTitleSort(state),
    },
  };
}
