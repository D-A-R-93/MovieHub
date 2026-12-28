"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import {
  ArrowLeft,
  CircleAlert,
  Loader2,
  RefreshCw,
  UserRound,
} from "lucide-react";

import { MediaImage } from "@/components/catalog/media-image";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";
import type { Locale, Messages } from "@/i18n/config";
import { classifyApiFailure } from "@/lib/api/errors";
import { usePersonCredits, usePersonDetail } from "@/lib/api/hooks";
import type { PersonCreditItem, PersonDetail } from "@/lib/api/schemas";
import { formatDate, formatYear } from "@/lib/format";
import { searchPath, titlePath } from "@/lib/routes";

type PersonMessages = Pick<Messages, "common" | "person">;

type PersonDetailViewProps = {
  locale: Locale;
  identifier: string;
  messages: PersonMessages;
};

function DetailRow({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-4">
      <dt className="text-xs leading-5 text-muted-foreground">{label}</dt>
      <dd className="text-end text-xs leading-5 font-medium text-foreground">
        {children}
      </dd>
    </div>
  );
}

function PersonCreditCard({
  item,
  locale,
  common,
}: {
  item: PersonCreditItem;
  locale: Locale;
  common: Messages["common"];
}) {
  const year = formatYear(item.title.first_release_date, locale);
  const kindLabel = item.title.kind === "movie" ? common.movie : common.tvShow;
  const role =
    item.credit_type === "cast"
      ? item.character_name
      : [item.job, item.department].filter(Boolean).join(" · ") || item.character_name;

  return (
    <article data-testid="person-credit-card" className="group">
      <Link
        href={titlePath(locale, item.title.slug || item.title.id)}
        className="block rounded-xl outline-none focus-visible:ring-2 focus-visible:ring-ring/60 focus-visible:ring-offset-2 focus-visible:ring-offset-background"
      >
        <MediaImage
          src={item.title.poster_url}
          alt=""
          sizes="(min-width: 1024px) 200px, (min-width: 640px) 168px, 144px"
          className="aspect-[2/3] w-full rounded-xl border border-white/[0.06] shadow-lg shadow-black/20 transition duration-300 group-hover:-translate-y-1 group-hover:border-primary/30 group-hover:shadow-black/40"
        />
        <div className="mt-2.5 space-y-1">
          <h3 className="line-clamp-2 text-sm leading-6 font-semibold text-foreground transition-colors group-hover:text-primary">
            {item.title.title}
          </h3>
          <p className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-muted-foreground">
            {year ? <span>{year}</span> : null}
            <span>{kindLabel}</span>
          </p>
          {role ? (
            <p className="line-clamp-1 text-xs text-muted-foreground/85">{role}</p>
          ) : null}
        </div>
      </Link>
    </article>
  );
}

function PersonCreditsSection({
  locale,
  identifier,
  messages,
}: {
  locale: Locale;
  identifier: string;
  messages: PersonMessages;
}) {
  const query = usePersonCredits(locale, identifier, true);
  const items = query.data?.pages.flatMap((page) => page.items) ?? [];

  return (
    <section aria-labelledby="person-credits-heading">
      <h2
        id="person-credits-heading"
        className="text-xl font-semibold tracking-tight text-foreground sm:text-2xl"
      >
        {messages.person.creditsHeading}
      </h2>

      <div className="mt-5">
        {query.isPending ? (
          <div>
            <span role="status" className="sr-only">
              {messages.common.loading}
            </span>
            <ul
              aria-hidden="true"
              className="grid grid-cols-2 gap-x-4 gap-y-7 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6"
            >
              {Array.from({ length: 12 }, (_, index) => (
                <li key={index} className="space-y-2.5">
                  <Skeleton className="aspect-[2/3] w-full rounded-xl" />
                  <Skeleton className="h-4 w-4/5" />
                  <Skeleton className="h-3 w-1/2" />
                </li>
              ))}
            </ul>
          </div>
        ) : query.isError && items.length === 0 ? (
          <div
            role="alert"
            className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm"
          >
            <p className="flex items-start gap-2">
              <CircleAlert aria-hidden="true" className="mt-1 size-4 shrink-0" />
              <span>{messages.person.errorDescription}</span>
            </p>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => void query.refetch()}
            >
              <RefreshCw aria-hidden="true" />
              {messages.common.retry}
            </Button>
          </div>
        ) : items.length === 0 ? (
          <p className="text-sm leading-7 text-muted-foreground">
            {messages.person.noCredits}
          </p>
        ) : (
          <>
            <ul
              aria-busy={query.isFetching}
              className="grid grid-cols-2 gap-x-4 gap-y-7 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6"
            >
              {items.map((item) => (
                <li key={item.id}>
                  <PersonCreditCard
                    item={item}
                    locale={locale}
                    common={messages.common}
                  />
                </li>
              ))}
            </ul>

            {query.isFetchNextPageError ? (
              <div
                role="alert"
                className="mt-8 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm"
              >
                <p>{messages.person.errorDescription}</p>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => void query.fetchNextPage()}
                >
                  <RefreshCw aria-hidden="true" />
                  {messages.common.retry}
                </Button>
              </div>
            ) : query.hasNextPage ? (
              <div className="mt-10 flex justify-center">
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => void query.fetchNextPage()}
                  disabled={query.isFetchingNextPage}
                >
                  {query.isFetchingNextPage ? (
                    <Loader2 aria-hidden="true" className="animate-spin" />
                  ) : null}
                  {query.isFetchingNextPage
                    ? messages.common.loading
                    : messages.person.loadMoreCredits}
                </Button>
              </div>
            ) : null}
          </>
        )}
      </div>
    </section>
  );
}

function PersonDetailContent({
  person,
  locale,
  identifier,
  messages,
}: {
  person: PersonDetail;
  locale: Locale;
  identifier: string;
  messages: PersonMessages;
}) {
  const { common, person: personCopy } = messages;
  const birthday = formatDate(person.birthday, locale);
  const deathday = formatDate(person.deathday, locale);

  return (
    <article data-testid="person-detail">
      <div className="relative isolate overflow-hidden border-b border-white/[0.07]">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 -z-10 bg-[radial-gradient(ellipse_70%_55%_at_20%_0%,oklch(0.84_0.11_83/14%),transparent_65%),radial-gradient(ellipse_45%_40%_at_100%_100%,oklch(0.45_0.12_265/18%),transparent_70%)]"
        />
        <div className="mx-auto w-full max-w-7xl px-4 py-8 sm:px-6 sm:py-10 lg:px-8">
          <Link
            href={searchPath(locale)}
            className="inline-flex items-center gap-1.5 rounded-md text-sm text-muted-foreground outline-none transition-colors hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/60"
          >
            <ArrowLeft aria-hidden="true" className="size-4 rtl:rotate-180" />
            {common.backToSearch}
          </Link>

          <div className="mt-6 flex flex-col gap-6 sm:flex-row sm:items-start sm:gap-8">
            <MediaImage
              src={person.profile_url}
              alt={person.name}
              sizes="(min-width: 640px) 192px, 160px"
              priority
              className="aspect-[2/3] w-40 shrink-0 rounded-2xl border border-white/10 shadow-2xl shadow-black/40 sm:w-48"
            />
            <div className="min-w-0">
              <Badge variant="secondary">
                <UserRound aria-hidden="true" />
                {personCopy.eyebrow}
              </Badge>
              <h1 className="mt-4 text-balance text-3xl leading-tight font-semibold tracking-tight text-foreground sm:text-4xl lg:text-5xl">
                {person.name}
              </h1>
              {person.known_for_department ? (
                <p className="mt-3 text-sm text-muted-foreground">
                  {personCopy.department}:{" "}
                  <span className="text-foreground/85">
                    {person.known_for_department}
                  </span>
                </p>
              ) : null}
            </div>
          </div>
        </div>
      </div>

      <div className="mx-auto grid w-full max-w-7xl gap-10 px-4 py-10 sm:px-6 lg:grid-cols-[minmax(0,1fr)_320px] lg:gap-12 lg:px-8">
        <div className="min-w-0 space-y-12">
          <section aria-labelledby="person-biography-heading">
            <h2
              id="person-biography-heading"
              className="text-xl font-semibold tracking-tight text-foreground sm:text-2xl"
            >
              {personCopy.biographyHeading}
            </h2>
            <p
              className={
                person.biography
                  ? "mt-4 max-w-3xl text-sm leading-8 whitespace-pre-line text-foreground/85 sm:text-base"
                  : "mt-4 text-sm leading-8 text-muted-foreground"
              }
            >
              {person.biography ?? personCopy.noBiography}
            </p>
          </section>

          <PersonCreditsSection
            locale={locale}
            identifier={identifier}
            messages={messages}
          />
        </div>

        <aside>
          <section
            aria-labelledby="person-details-heading"
            className="rounded-2xl border border-white/[0.07] bg-white/[0.025] p-5"
          >
            <h2
              id="person-details-heading"
              className="text-base font-semibold text-foreground"
            >
              {personCopy.detailsHeading}
            </h2>
            <dl className="mt-4 space-y-3">
              <DetailRow label={personCopy.department}>
                {person.known_for_department ?? common.unknown}
              </DetailRow>
              {birthday ? (
                <DetailRow label={personCopy.birthday}>{birthday}</DetailRow>
              ) : null}
              {deathday ? (
                <DetailRow label={personCopy.deathday}>{deathday}</DetailRow>
              ) : null}
              {person.place_of_birth ? (
                <DetailRow label={personCopy.placeOfBirth}>
                  {person.place_of_birth}
                </DetailRow>
              ) : null}
            </dl>
          </section>
        </aside>
      </div>
    </article>
  );
}

function PersonDetailLoading({ label }: { label: string }) {
  return (
    <div
      data-testid="person-loading"
      className="mx-auto w-full max-w-7xl px-4 py-8 sm:px-6 lg:px-8"
    >
      <span role="status" className="sr-only">
        {label}
      </span>
      <div aria-hidden="true">
        <Skeleton className="h-4 w-28" />
        <div className="mt-6 flex flex-col gap-6 sm:flex-row sm:gap-8">
          <Skeleton className="aspect-[2/3] w-40 shrink-0 rounded-2xl sm:w-48" />
          <div className="flex-1 space-y-4">
            <Skeleton className="h-5 w-20 rounded-full" />
            <Skeleton className="h-10 w-2/3" />
            <Skeleton className="h-4 w-1/3" />
            <Skeleton className="mt-6 h-24 w-full rounded-2xl" />
          </div>
        </div>
      </div>
    </div>
  );
}

export function PersonDetailView({
  locale,
  identifier,
  messages,
}: PersonDetailViewProps) {
  const query = usePersonDetail(locale, identifier);

  if (query.isPending) {
    return <PersonDetailLoading label={messages.person.loadingLabel} />;
  }

  if (query.isError) {
    if (classifyApiFailure(query.error) === "not_found") {
      return (
        <div className="mx-auto w-full max-w-3xl px-4 py-16 sm:px-6">
          <EmptyState
            testId="person-not-found"
            headingLevel="h1"
            icon={<UserRound />}
            title={messages.person.notFoundTitle}
            description={messages.person.notFoundDescription}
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
          data-testid="person-error"
          className="rounded-2xl border border-destructive/30 bg-destructive/10 p-6"
        >
          <div role="alert" className="flex items-start gap-3">
            <CircleAlert aria-hidden="true" className="mt-1 size-5 shrink-0" />
            <div className="space-y-1">
              <h1 className="text-xl font-semibold text-foreground">
                {messages.person.errorTitle}
              </h1>
              <p className="text-sm leading-7 text-muted-foreground">
                {messages.person.errorDescription}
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
    <PersonDetailContent
      person={query.data}
      identifier={identifier}
      locale={locale}
      messages={messages}
    />
  );
}
