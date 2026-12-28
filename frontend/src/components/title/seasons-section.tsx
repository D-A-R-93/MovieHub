"use client";

import { useState } from "react";
import { ChevronDown, CircleAlert, Loader2, RefreshCw } from "lucide-react";

import { MediaImage } from "@/components/catalog/media-image";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { Locale, Messages } from "@/i18n/config";
import { useSeasonEpisodes, useTvShowSeasons } from "@/lib/api/hooks";
import type { SeasonSummary } from "@/lib/api/schemas";
import { formatDate, formatNumber, formatRuntime, interpolate } from "@/lib/format";
import { cn } from "@/lib/utils";

type TitleMessages = Pick<Messages, "common" | "title">;

type SeasonsSectionProps = {
  locale: Locale;
  identifier: string;
  messages: TitleMessages;
};

function SectionError({
  message,
  retryLabel,
  onRetry,
}: {
  message: string;
  retryLabel: string;
  onRetry: () => void;
}) {
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm"
    >
      <p className="flex items-start gap-2">
        <CircleAlert aria-hidden="true" className="mt-1 size-4 shrink-0" />
        <span>{message}</span>
      </p>
      <Button type="button" variant="outline" size="sm" onClick={onRetry}>
        <RefreshCw aria-hidden="true" />
        {retryLabel}
      </Button>
    </div>
  );
}

function SeasonEpisodes({
  locale,
  season,
  messages,
}: {
  locale: Locale;
  season: SeasonSummary;
  messages: TitleMessages;
}) {
  const query = useSeasonEpisodes(locale, season.id, true);
  const episodes = query.data?.pages.flatMap((page) => page.items) ?? [];

  return (
    <div id={`season-${season.id}-episodes`} className="space-y-3 px-3 pb-4 sm:ps-[4.5rem]">
      {season.overview ? (
        <p className="text-sm leading-7 text-muted-foreground">{season.overview}</p>
      ) : null}

      {query.isPending ? (
        <div>
          <span role="status" className="sr-only">
            {messages.common.loading}
          </span>
          <ul aria-hidden="true" className="space-y-3">
            {Array.from({ length: 3 }, (_, index) => (
              <li
                key={index}
                className="flex gap-3 rounded-xl border border-white/[0.06] p-3"
              >
                <Skeleton className="hidden aspect-video w-36 shrink-0 rounded-lg sm:block" />
                <div className="flex-1 space-y-2 pt-1">
                  <Skeleton className="h-3.5 w-1/3" />
                  <Skeleton className="h-4 w-2/3" />
                  <Skeleton className="h-3 w-full" />
                </div>
              </li>
            ))}
          </ul>
        </div>
      ) : query.isError && episodes.length === 0 ? (
        <SectionError
          message={messages.title.episodesError}
          retryLabel={messages.common.retry}
          onRetry={() => void query.refetch()}
        />
      ) : episodes.length === 0 ? (
        <p className="text-sm leading-7 text-muted-foreground">
          {messages.title.episodesEmpty}
        </p>
      ) : (
        <>
          <ol className="space-y-3">
            {episodes.map((episode) => {
              const episodeLabel = interpolate(messages.title.episodeLabel, {
                number: formatNumber(episode.episode_number, locale, {
                  useGrouping: false,
                }),
              });
              const airDate = formatDate(episode.air_date, locale);
              const runtime = formatRuntime(
                episode.runtime_minutes,
                locale,
                messages.title.episodeRuntime,
              );

              return (
                <li
                  key={episode.id}
                  className="flex gap-3 rounded-xl border border-white/[0.06] bg-black/10 p-3"
                >
                  <MediaImage
                    src={episode.still_url}
                    alt=""
                    sizes="144px"
                    className="hidden aspect-video w-36 shrink-0 rounded-lg border border-white/10 sm:block"
                  />
                  <div className="min-w-0 flex-1 space-y-1">
                    <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                      <Badge variant="secondary">{episodeLabel}</Badge>
                      {airDate ? <span>{airDate}</span> : null}
                      {runtime ? <span>{runtime}</span> : null}
                    </div>
                    <h4 className="text-sm font-semibold text-foreground">
                      {episode.name}
                    </h4>
                    {episode.overview ? (
                      <p className="text-xs leading-6 text-muted-foreground">
                        {episode.overview}
                      </p>
                    ) : null}
                  </div>
                </li>
              );
            })}
          </ol>

          {query.isFetchNextPageError ? (
            <SectionError
              message={messages.title.episodesError}
              retryLabel={messages.common.retry}
              onRetry={() => void query.fetchNextPage()}
            />
          ) : query.hasNextPage ? (
            <div className="flex justify-center">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => void query.fetchNextPage()}
                disabled={query.isFetchingNextPage}
              >
                {query.isFetchingNextPage ? (
                  <Loader2 aria-hidden="true" className="animate-spin" />
                ) : null}
                {query.isFetchingNextPage
                  ? messages.common.loading
                  : messages.common.loadMore}
              </Button>
            </div>
          ) : null}
        </>
      )}
    </div>
  );
}

export function SeasonsSection({
  locale,
  identifier,
  messages,
}: SeasonsSectionProps) {
  const query = useTvShowSeasons(locale, identifier, true);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const seasons = query.data?.items ?? [];

  return (
    <section aria-labelledby="title-seasons-heading">
      <h2
        id="title-seasons-heading"
        className="text-xl font-semibold tracking-tight text-foreground sm:text-2xl"
      >
        {messages.title.seasonsHeading}
      </h2>

      <div className="mt-5">
        {query.isPending ? (
          <div>
            <span role="status" className="sr-only">
              {messages.common.loading}
            </span>
            <ul aria-hidden="true" className="space-y-3">
              {Array.from({ length: 3 }, (_, index) => (
                <li
                  key={index}
                  className="flex items-center gap-3 rounded-2xl border border-white/[0.06] p-3"
                >
                  <Skeleton className="size-4 rounded" />
                  <Skeleton className="aspect-[2/3] w-12 rounded-md sm:w-14" />
                  <div className="flex-1 space-y-2">
                    <Skeleton className="h-4 w-1/3" />
                    <Skeleton className="h-3 w-1/4" />
                  </div>
                </li>
              ))}
            </ul>
          </div>
        ) : query.isError ? (
          <SectionError
            message={messages.title.errorDescription}
            retryLabel={messages.common.retry}
            onRetry={() => void query.refetch()}
          />
        ) : seasons.length === 0 ? (
          <p className="text-sm leading-7 text-muted-foreground">
            {messages.title.noSeasons}
          </p>
        ) : (
          <ul className="space-y-3">
            {seasons.map((season) => {
              const expanded = expandedId === season.id;
              const seasonNumber = formatNumber(season.season_number, locale, {
                useGrouping: false,
              });
              const seasonName =
                season.name.trim() !== ""
                  ? season.name
                  : interpolate(messages.title.seasonLabel, { number: seasonNumber });
              const airDate = formatDate(season.air_date, locale);

              return (
                <li
                  key={season.id}
                  className="overflow-hidden rounded-2xl border border-white/[0.07] bg-white/[0.02]"
                >
                  <button
                    type="button"
                    onClick={() => setExpandedId(expanded ? null : season.id)}
                    aria-expanded={expanded}
                    aria-controls={`season-${season.id}-episodes`}
                    className="flex w-full items-center gap-3 p-3 text-start outline-none transition-colors hover:bg-white/[0.04] focus-visible:ring-2 focus-visible:ring-ring/60"
                  >
                    <ChevronDown
                      aria-hidden="true"
                      className={cn(
                        "size-4 shrink-0 text-muted-foreground transition-transform",
                        expanded && "rotate-180",
                      )}
                    />
                    <MediaImage
                      src={season.poster_url}
                      alt=""
                      sizes="56px"
                      className="aspect-[2/3] w-12 shrink-0 rounded-md border border-white/10 sm:w-14"
                    />
                    <span className="min-w-0 flex-1">
                      <span className="block text-sm font-semibold text-foreground">
                        {seasonName}
                      </span>
                      <span className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-muted-foreground">
                        {airDate ? <span>{airDate}</span> : null}
                        {season.episode_count !== null ? (
                          <span>
                            {formatNumber(season.episode_count, locale)}{" "}
                            {messages.common.episodes}
                          </span>
                        ) : null}
                      </span>
                    </span>
                  </button>

                  {expanded ? (
                    <SeasonEpisodes
                      locale={locale}
                      season={season}
                      messages={messages}
                    />
                  ) : null}
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </section>
  );
}
