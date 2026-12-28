"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import {
  ArrowLeft,
  CalendarDays,
  CircleAlert,
  Clock,
  Film,
  RefreshCw,
  Star,
  Tv,
  TvMinimalPlay,
} from "lucide-react";

import { MediaImage } from "@/components/catalog/media-image";
import { SeasonsSection } from "@/components/title/seasons-section";
import { TitleCreditsSection } from "@/components/title/title-credits-section";
import { TitleRatingsSection } from "@/components/title/title-ratings-section";
import { TitleVideosSection } from "@/components/title/title-videos-section";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";
import type { Locale, Messages } from "@/i18n/config";
import { classifyApiFailure } from "@/lib/api/errors";
import { useTitleDetail } from "@/lib/api/hooks";
import type { TitleDetail } from "@/lib/api/schemas";
import {
  formatDate,
  formatNumber,
  formatRating,
  formatVoteCount,
} from "@/lib/format";
import { searchPath } from "@/lib/routes";
import { isAllowedTmdbImageUrl } from "@/lib/url";

type TitleMessages = Pick<Messages, "common" | "title">;

type TitleDetailViewProps = {
  locale: Locale;
  identifier: string;
  messages: TitleMessages;
};

function statusLabel(
  status: string,
  labels: Messages["title"]["statusValues"],
): string {
  return (labels as Record<string, string>)[status] ?? status;
}

function DetailRow({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  return (
    <div className="flex items-start justify-between gap-4">
      <dt className="text-xs leading-5 text-muted-foreground">{label}</dt>
      <dd className="text-end text-xs leading-5 font-medium text-foreground">
        {children}
      </dd>
    </div>
  );
}

function TitleDetailContent({
  title,
  locale,
  identifier,
  messages,
}: {
  title: TitleDetail;
  locale: Locale;
  identifier: string;
  messages: TitleMessages;
}) {
  const { common, title: titleCopy } = messages;
  const kindLabel = title.kind === "movie" ? common.movie : common.tvShow;
  const releaseDate = formatDate(title.first_release_date, locale);
  const showRating = title.vote_count > 0;
  const originalTitleShown =
    title.original_title.trim() !== "" &&
    title.original_title.trim() !== title.title.trim();

  const runtimeLabel =
    title.movie?.runtime_minutes && title.movie.runtime_minutes > 0
      ? `${formatNumber(title.movie.runtime_minutes, locale)} ${common.minutesShort}`
      : null;
  const seasonCountLabel =
    title.tv_show?.number_of_seasons !== null &&
    title.tv_show?.number_of_seasons !== undefined
      ? `${formatNumber(title.tv_show.number_of_seasons, locale)} ${common.seasons}`
      : null;
  const episodeCountLabel =
    title.tv_show?.number_of_episodes !== null &&
    title.tv_show?.number_of_episodes !== undefined
      ? `${formatNumber(title.tv_show.number_of_episodes, locale)} ${common.episodes}`
      : null;
  const lastAirDate = formatDate(title.tv_show?.last_air_date, locale);

  return (
    <article data-testid="title-detail">
      <div className="relative isolate overflow-hidden border-b border-white/[0.07]">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 -z-20 bg-[radial-gradient(ellipse_75%_55%_at_20%_0%,oklch(0.84_0.11_83/14%),transparent_65%),radial-gradient(ellipse_45%_40%_at_100%_100%,oklch(0.45_0.12_265/18%),transparent_70%)]"
        />
        {isAllowedTmdbImageUrl(title.backdrop_url) ? (
          <div className="absolute inset-0 -z-20">
            <MediaImage
              src={title.backdrop_url}
              alt=""
              sizes="100vw"
              priority
              className="size-full"
              imageClassName="object-cover opacity-30"
            />
          </div>
        ) : null}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 -z-10 bg-gradient-to-t from-background via-background/85 to-background/40"
        />

        <div className="mx-auto w-full max-w-7xl px-4 py-8 sm:px-6 sm:py-10 lg:px-8">
          <Link
            href={searchPath(locale)}
            className="inline-flex items-center gap-1.5 rounded-md text-sm text-muted-foreground outline-none transition-colors hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/60"
          >
            <ArrowLeft aria-hidden="true" className="size-4 rtl:rotate-180" />
            {common.backToSearch}
          </Link>

          <div className="mt-6 grid gap-8 md:grid-cols-[210px_minmax(0,1fr)] lg:grid-cols-[250px_minmax(0,1fr)] lg:gap-10">
            <MediaImage
              src={title.poster_url}
              alt={title.title}
              sizes="(min-width: 1024px) 250px, (min-width: 768px) 210px, 224px"
              priority
              className="mx-auto aspect-[2/3] w-48 rounded-2xl border border-white/10 shadow-2xl shadow-black/50 sm:w-56 md:mx-0 md:w-full"
            />

            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <Badge>
                  {title.kind === "movie" ? (
                    <Film aria-hidden="true" />
                  ) : (
                    <Tv aria-hidden="true" />
                  )}
                  {kindLabel}
                </Badge>
                <Badge variant="secondary">
                  {statusLabel(title.status, titleCopy.statusValues)}
                </Badge>
              </div>

              <h1 className="mt-4 text-balance text-3xl leading-tight font-semibold tracking-tight text-foreground sm:text-4xl lg:text-5xl">
                {title.title}
              </h1>

              {title.tagline ? (
                <p className="mt-3 text-base leading-7 text-primary/90 italic">
                  “{title.tagline}”
                </p>
              ) : null}

              {originalTitleShown ? (
                <p className="mt-2 text-sm text-muted-foreground">
                  <span>{common.originalTitle}: </span>
                  <span dir="auto">{title.original_title}</span>
                </p>
              ) : null}

              <div className="mt-5 flex flex-wrap items-center gap-x-5 gap-y-2 text-sm text-muted-foreground">
                {showRating ? (
                  <span className="inline-flex items-center gap-1.5">
                    <Star
                      aria-hidden="true"
                      className="size-4 fill-primary text-primary"
                    />
                    <span className="font-semibold text-foreground">
                      <span className="sr-only">{common.rating}: </span>
                      {formatRating(title.vote_average, locale)}
                    </span>
                    <span className="text-xs">
                      ({formatVoteCount(title.vote_count, locale)} {common.votes})
                    </span>
                  </span>
                ) : null}
                {releaseDate ? (
                  <span className="inline-flex items-center gap-1.5">
                    <CalendarDays aria-hidden="true" className="size-4" />
                    {releaseDate}
                  </span>
                ) : null}
                {runtimeLabel ? (
                  <span className="inline-flex items-center gap-1.5">
                    <Clock aria-hidden="true" className="size-4" />
                    {runtimeLabel}
                  </span>
                ) : null}
              </div>

              {title.genres.length > 0 ? (
                <ul
                  aria-label={titleCopy.genresHeading}
                  className="mt-5 flex flex-wrap gap-2"
                >
                  {title.genres.map((genre) => (
                    <li key={genre.id}>
                      <Link
                        href={searchPath(locale, { genre: genre.slug })}
                        className="inline-flex rounded-full outline-none transition-opacity hover:opacity-85 focus-visible:ring-2 focus-visible:ring-ring/60"
                      >
                        <Badge variant="secondary">{genre.name}</Badge>
                      </Link>
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
          </div>
        </div>
      </div>

      <div className="mx-auto grid w-full max-w-7xl gap-10 px-4 py-10 sm:px-6 lg:grid-cols-[minmax(0,1fr)_340px] lg:gap-12 lg:px-8">
        <div className="min-w-0 space-y-12">
          <section aria-labelledby="title-overview-heading">
            <h2
              id="title-overview-heading"
              className="text-xl font-semibold tracking-tight text-foreground sm:text-2xl"
            >
              {titleCopy.overviewHeading}
            </h2>
            <p
              className={
                title.overview
                  ? "mt-4 max-w-3xl text-sm leading-8 text-foreground/85 sm:text-base"
                  : "mt-4 text-sm leading-8 text-muted-foreground"
              }
            >
              {title.overview ?? titleCopy.noOverview}
            </p>
          </section>

          <TitleCreditsSection
            locale={locale}
            identifier={identifier}
            messages={messages}
          />

          <TitleVideosSection
            locale={locale}
            identifier={identifier}
            messages={messages}
          />

          {title.kind === "tv_show" ? (
            <SeasonsSection
              locale={locale}
              identifier={identifier}
              messages={messages}
            />
          ) : null}
        </div>

        <aside className="space-y-6">
          <section
            aria-labelledby="title-watch-heading"
            data-testid="playback-unavailable"
            className="rounded-2xl border border-white/[0.07] bg-white/[0.025] p-5"
          >
            <div className="flex items-center gap-2">
              <TvMinimalPlay aria-hidden="true" className="size-4 text-primary" />
              <h2
                id="title-watch-heading"
                className="text-base font-semibold text-foreground"
              >
                {titleCopy.watchHeading}
              </h2>
            </div>
            <div
              role="note"
              className="mt-4 rounded-xl border border-warning/25 bg-warning/[0.06] p-3.5"
            >
              <p className="text-sm font-medium text-warning">
                {titleCopy.watchUnavailableTitle}
              </p>
              <p className="mt-1.5 text-xs leading-6 text-muted-foreground">
                {titleCopy.watchUnavailableDescription}
              </p>
            </div>
          </section>

          <section
            aria-labelledby="title-details-heading"
            className="rounded-2xl border border-white/[0.07] bg-white/[0.025] p-5"
          >
            <h2
              id="title-details-heading"
              className="text-base font-semibold text-foreground"
            >
              {titleCopy.detailsHeading}
            </h2>
            <dl className="mt-4 space-y-3">
              <DetailRow label={common.status}>
                {statusLabel(title.status, titleCopy.statusValues)}
              </DetailRow>
              <DetailRow label={common.releaseDate}>
                {releaseDate ?? common.unknown}
              </DetailRow>
              {runtimeLabel ? (
                <DetailRow label={common.runtime}>{runtimeLabel}</DetailRow>
              ) : null}
              {seasonCountLabel ? (
                <DetailRow label={common.seasons}>{seasonCountLabel}</DetailRow>
              ) : null}
              {episodeCountLabel ? (
                <DetailRow label={common.episodes}>{episodeCountLabel}</DetailRow>
              ) : null}
              {title.kind === "tv_show" ? (
                <DetailRow label={titleCopy.lastAirDate}>
                  {lastAirDate ?? common.unknown}
                </DetailRow>
              ) : null}
              <DetailRow label={titleCopy.languageLabel}>
                <span dir="ltr">{title.original_language.toUpperCase()}</span>
              </DetailRow>
            </dl>
          </section>

          <TitleRatingsSection
            locale={locale}
            identifier={identifier}
            messages={messages}
          />
        </aside>
      </div>
    </article>
  );
}

function TitleDetailLoading({ label }: { label: string }) {
  return (
    <div
      data-testid="title-loading"
      className="mx-auto w-full max-w-7xl px-4 py-8 sm:px-6 lg:px-8"
    >
      <span role="status" className="sr-only">
        {label}
      </span>
      <div aria-hidden="true">
        <Skeleton className="h-4 w-28" />
        <div className="mt-6 grid gap-8 md:grid-cols-[210px_minmax(0,1fr)] lg:grid-cols-[250px_minmax(0,1fr)]">
          <Skeleton className="mx-auto aspect-[2/3] w-48 rounded-2xl sm:w-56 md:mx-0 md:w-full" />
          <div className="space-y-4">
            <div className="flex gap-2">
              <Skeleton className="h-5 w-16 rounded-full" />
              <Skeleton className="h-5 w-20 rounded-full" />
            </div>
            <Skeleton className="h-10 w-3/4" />
            <Skeleton className="h-4 w-1/2" />
            <Skeleton className="h-4 w-2/3" />
            <Skeleton className="h-24 w-full rounded-2xl" />
          </div>
        </div>
        <div className="mt-10 grid gap-8 lg:grid-cols-[minmax(0,1fr)_340px]">
          <div className="space-y-4">
            <Skeleton className="h-6 w-32" />
            <Skeleton className="h-24 w-full rounded-2xl" />
          </div>
          <Skeleton className="h-48 w-full rounded-2xl" />
        </div>
      </div>
    </div>
  );
}

export function TitleDetailView({
  locale,
  identifier,
  messages,
}: TitleDetailViewProps) {
  const query = useTitleDetail(locale, identifier);

  if (query.isPending) {
    return <TitleDetailLoading label={messages.title.loadingLabel} />;
  }

  if (query.isError) {
    if (classifyApiFailure(query.error) === "not_found") {
      return (
        <div className="mx-auto w-full max-w-3xl px-4 py-16 sm:px-6">
          <EmptyState
            testId="title-not-found"
            headingLevel="h1"
            icon={<Film />}
            title={messages.title.notFoundTitle}
            description={messages.title.notFoundDescription}
            action={
              <>
                <Button asChild>
                  <Link href={searchPath(locale)}>{messages.common.backToSearch}</Link>
                </Button>
                <Button asChild variant="outline">
                  <Link href={`/${locale}`}>{messages.common.backHome}</Link>
                </Button>
              </>
            }
          />
        </div>
      );
    }

    return (
      <div className="mx-auto w-full max-w-3xl px-4 py-16 sm:px-6">
        <div
          data-testid="title-error"
          className="rounded-2xl border border-destructive/30 bg-destructive/10 p-6"
        >
          <div role="alert" className="flex items-start gap-3">
            <CircleAlert aria-hidden="true" className="mt-1 size-5 shrink-0" />
            <div className="space-y-1">
              <h1 className="text-xl font-semibold text-foreground">
                {messages.title.errorTitle}
              </h1>
              <p className="text-sm leading-7 text-muted-foreground">
                {messages.title.errorDescription}
              </p>
            </div>
          </div>
          <div className="mt-6 flex flex-wrap gap-3">
            <Button
              type="button"
              onClick={() => void query.refetch()}
              disabled={query.isFetching}
            >
              <RefreshCw aria-hidden="true" />
              {messages.common.retry}
            </Button>
            <Button asChild variant="outline">
              <Link href={searchPath(locale)}>{messages.common.backToSearch}</Link>
            </Button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <TitleDetailContent
      title={query.data}
      identifier={identifier}
      locale={locale}
      messages={messages}
    />
  );
}
