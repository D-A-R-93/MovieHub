"use client";

import { useInfiniteQuery, useQuery } from "@tanstack/react-query";

import type { Locale } from "@/i18n/config";
import { apiFetch, type QueryParams } from "@/lib/api/client";
import {
  episodePageSchema,
  externalRatingPageSchema,
  genrePageSchema,
  personCreditPageSchema,
  personDetailSchema,
  personPageSchema,
  seasonPageSchema,
  titleAvailabilitySchema,
  titleCreditPageSchema,
  titleDetailSchema,
  titlePageSchema,
  videoPageSchema,
  type MediaKind,
} from "@/lib/api/schemas";
import {
  effectiveTitleSort,
  type SearchState,
} from "@/lib/search-params";

export const CATALOG_STALE_TIME = 60_000;
export const CREDITS_PAGE_SIZE = 20;
export const EPISODES_PAGE_SIZE = 50;

function encodeIdentifier(identifier: string): string {
  return encodeURIComponent(identifier);
}

export function titleRailQueryKey(
  locale: Locale,
  kind: MediaKind,
  sort: "popularity" | "rating",
  limit = 12,
) {
  return ["catalog", "rail", locale, kind, sort, limit] as const;
}

export function useTitleRail(
  locale: Locale,
  kind: MediaKind,
  sort: "popularity" | "rating",
  limit = 12,
) {
  return useQuery({
    queryKey: titleRailQueryKey(locale, kind, sort, limit),
    staleTime: CATALOG_STALE_TIME,
    queryFn: ({ signal }) =>
      apiFetch({
        path: kind === "movie" ? "/movies" : "/tv-shows",
        params: { locale, sort, limit },
        schema: titlePageSchema,
        signal,
      }),
  });
}

export function titleResultsQueryKey(locale: Locale, state: SearchState) {
  return [
    "catalog",
    "titles",
    locale,
    state.q.trim(),
    state.kind,
    state.genre.trim(),
    state.yearFrom.trim(),
    state.yearTo.trim(),
    state.minRating.trim(),
    state.language.trim().toLowerCase(),
    effectiveTitleSort(state),
  ] as const;
}

function titleSearchParams(locale: Locale, state: SearchState): QueryParams {
  const q = state.q.trim();
  const shared: QueryParams = {
    locale,
    kind: state.kind,
    genre: state.genre.trim(),
    year_from: state.yearFrom.trim(),
    year_to: state.yearTo.trim(),
    min_rating: state.minRating.trim(),
    language: state.language.trim().toLowerCase(),
    sort: effectiveTitleSort(state),
  };
  return q !== "" ? { ...shared, q } : shared;
}

export function useTitleResults(
  locale: Locale,
  state: SearchState,
  enabled = true,
) {
  const hasQuery = state.q.trim() !== "";
  return useInfiniteQuery({
    queryKey: titleResultsQueryKey(locale, state),
    enabled: enabled && state.mode === "titles",
    staleTime: CATALOG_STALE_TIME,
    initialPageParam: null as string | null,
    queryFn: ({ pageParam, signal }) =>
      apiFetch({
        path: hasQuery ? "/search" : "/titles",
        params: { ...titleSearchParams(locale, state), cursor: pageParam },
        schema: titlePageSchema,
        signal,
      }),
    getNextPageParam: (lastPage) => lastPage.next_cursor,
  });
}

export function peopleResultsQueryKey(locale: Locale, q: string) {
  return ["catalog", "people", locale, q.trim()] as const;
}

export function usePeopleResults(
  locale: Locale,
  state: SearchState,
  enabled = true,
) {
  const q = state.q.trim();
  return useInfiniteQuery({
    queryKey: peopleResultsQueryKey(locale, q),
    enabled: enabled && state.mode === "people" && q !== "",
    staleTime: CATALOG_STALE_TIME,
    initialPageParam: null as string | null,
    queryFn: ({ pageParam, signal }) =>
      apiFetch({
        path: "/search/people",
        params: { q, locale, cursor: pageParam },
        schema: personPageSchema,
        signal,
      }),
    getNextPageParam: (lastPage) => lastPage.next_cursor,
  });
}

export function genresQueryKey(locale: Locale) {
  return ["catalog", "genres", locale] as const;
}

export function useGenres(locale: Locale, enabled = true) {
  return useQuery({
    queryKey: genresQueryKey(locale),
    enabled,
    staleTime: CATALOG_STALE_TIME,
    queryFn: ({ signal }) =>
      apiFetch({
        path: "/genres",
        params: { locale, limit: 100 },
        schema: genrePageSchema,
        signal,
      }),
  });
}

export function titleDetailQueryKey(locale: Locale, identifier: string) {
  return ["catalog", "title", locale, identifier] as const;
}

export function useTitleDetail(locale: Locale, identifier: string) {
  return useQuery({
    queryKey: titleDetailQueryKey(locale, identifier),
    staleTime: CATALOG_STALE_TIME,
    queryFn: ({ signal }) =>
      apiFetch({
        path: `/titles/${encodeIdentifier(identifier)}`,
        params: { locale },
        schema: titleDetailSchema,
        signal,
      }),
  });
}

export function titleAvailabilityQueryKey(locale: Locale, identifier: string) {
  return ["catalog", "title-availability", locale, identifier] as const;
}

export function useTitleAvailability(locale: Locale, identifier: string) {
  return useQuery({
    queryKey: titleAvailabilityQueryKey(locale, identifier),
    staleTime: CATALOG_STALE_TIME,
    queryFn: ({ signal }) =>
      apiFetch({
        path: `/titles/${encodeIdentifier(identifier)}/availability`,
        schema: titleAvailabilitySchema,
        signal,
      }),
  });
}

export function titleCreditsQueryKey(locale: Locale, identifier: string) {
  return ["catalog", "title-credits", locale, identifier] as const;
}

export function useTitleCredits(
  locale: Locale,
  identifier: string,
  enabled = true,
) {
  return useInfiniteQuery({
    queryKey: titleCreditsQueryKey(locale, identifier),
    enabled,
    staleTime: CATALOG_STALE_TIME,
    initialPageParam: null as string | null,
    queryFn: ({ pageParam, signal }) =>
      apiFetch({
        path: `/titles/${encodeIdentifier(identifier)}/credits`,
        params: { locale, limit: CREDITS_PAGE_SIZE, cursor: pageParam },
        schema: titleCreditPageSchema,
        signal,
      }),
    getNextPageParam: (lastPage) => lastPage.next_cursor,
  });
}

export function titleVideosQueryKey(locale: Locale, identifier: string) {
  return ["catalog", "title-videos", locale, identifier] as const;
}

export function useTitleVideos(locale: Locale, identifier: string) {
  return useQuery({
    queryKey: titleVideosQueryKey(locale, identifier),
    staleTime: CATALOG_STALE_TIME,
    queryFn: ({ signal }) =>
      apiFetch({
        path: `/titles/${encodeIdentifier(identifier)}/videos`,
        params: { locale, limit: 100 },
        schema: videoPageSchema,
        signal,
      }),
  });
}

export function titleExternalRatingsQueryKey(locale: Locale, identifier: string) {
  return ["catalog", "title-ratings", locale, identifier] as const;
}

export function useTitleExternalRatings(locale: Locale, identifier: string) {
  return useQuery({
    queryKey: titleExternalRatingsQueryKey(locale, identifier),
    staleTime: CATALOG_STALE_TIME,
    queryFn: ({ signal }) =>
      apiFetch({
        path: `/titles/${encodeIdentifier(identifier)}/external-ratings`,
        params: { locale, limit: 100 },
        schema: externalRatingPageSchema,
        signal,
      }),
  });
}

export function tvShowSeasonsQueryKey(locale: Locale, identifier: string) {
  return ["catalog", "tv-seasons", locale, identifier] as const;
}

export function useTvShowSeasons(
  locale: Locale,
  identifier: string,
  enabled = true,
) {
  return useQuery({
    queryKey: tvShowSeasonsQueryKey(locale, identifier),
    enabled,
    staleTime: CATALOG_STALE_TIME,
    queryFn: ({ signal }) =>
      apiFetch({
        path: `/tv-shows/${encodeIdentifier(identifier)}/seasons`,
        params: { locale, limit: 100 },
        schema: seasonPageSchema,
        signal,
      }),
  });
}

export function seasonEpisodesQueryKey(locale: Locale, seasonId: string) {
  return ["catalog", "season-episodes", locale, seasonId] as const;
}

export function useSeasonEpisodes(
  locale: Locale,
  seasonId: string,
  enabled = true,
) {
  return useInfiniteQuery({
    queryKey: seasonEpisodesQueryKey(locale, seasonId),
    enabled,
    staleTime: CATALOG_STALE_TIME,
    initialPageParam: null as string | null,
    queryFn: ({ pageParam, signal }) =>
      apiFetch({
        path: `/seasons/${encodeIdentifier(seasonId)}/episodes`,
        params: { locale, limit: EPISODES_PAGE_SIZE, cursor: pageParam },
        schema: episodePageSchema,
        signal,
      }),
    getNextPageParam: (lastPage) => lastPage.next_cursor,
  });
}

export function personDetailQueryKey(locale: Locale, identifier: string) {
  return ["catalog", "person", locale, identifier] as const;
}

export function usePersonDetail(locale: Locale, identifier: string) {
  return useQuery({
    queryKey: personDetailQueryKey(locale, identifier),
    staleTime: CATALOG_STALE_TIME,
    queryFn: ({ signal }) =>
      apiFetch({
        path: `/people/${encodeIdentifier(identifier)}`,
        params: { locale },
        schema: personDetailSchema,
        signal,
      }),
  });
}

export function personCreditsQueryKey(locale: Locale, identifier: string) {
  return ["catalog", "person-credits", locale, identifier] as const;
}

export function usePersonCredits(
  locale: Locale,
  identifier: string,
  enabled = true,
) {
  return useInfiniteQuery({
    queryKey: personCreditsQueryKey(locale, identifier),
    enabled,
    staleTime: CATALOG_STALE_TIME,
    initialPageParam: null as string | null,
    queryFn: ({ pageParam, signal }) =>
      apiFetch({
        path: `/people/${encodeIdentifier(identifier)}/credits`,
        params: { locale, limit: CREDITS_PAGE_SIZE, cursor: pageParam },
        schema: personCreditPageSchema,
        signal,
      }),
    getNextPageParam: (lastPage) => lastPage.next_cursor,
  });
}
