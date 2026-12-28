"use client";

import Link from "next/link";
import { Compass, Film, Search, Tv } from "lucide-react";

import { TitleRail } from "@/components/catalog/title-rail";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import type { Locale, Messages } from "@/i18n/config";
import { useTitleRail } from "@/lib/api/hooks";
import { searchPath } from "@/lib/routes";

type HomeMessages = Pick<Messages, "common" | "home">;

type HomeExperienceProps = {
  locale: Locale;
  messages: HomeMessages;
};

export function HomeExperience({ locale, messages }: HomeExperienceProps) {
  const popularMovies = useTitleRail(locale, "movie", "popularity");
  const popularTv = useTitleRail(locale, "tv_show", "popularity");
  const topRatedMovies = useTitleRail(locale, "movie", "rating");
  const topRatedTv = useTitleRail(locale, "tv_show", "rating");

  const rails = [
    {
      id: "popular-movies",
      heading: messages.home.rails.popularMovies,
      viewAllHref: searchPath(locale, { kind: "movie" }),
      query: popularMovies,
    },
    {
      id: "popular-tv",
      heading: messages.home.rails.popularTv,
      viewAllHref: searchPath(locale, { kind: "tv_show" }),
      query: popularTv,
    },
    {
      id: "top-rated-movies",
      heading: messages.home.rails.topRatedMovies,
      viewAllHref: searchPath(locale, { kind: "movie", sort: "rating" }),
      query: topRatedMovies,
    },
    {
      id: "top-rated-tv",
      heading: messages.home.rails.topRatedTv,
      viewAllHref: searchPath(locale, { kind: "tv_show", sort: "rating" }),
      query: topRatedTv,
    },
  ];

  const catalogIsEmpty = rails.every(
    (rail) => rail.query.isSuccess && rail.query.data.items.length === 0,
  );

  return (
    <div className="mx-auto w-full max-w-7xl px-4 py-8 sm:px-6 sm:py-12 lg:px-8">
      <section
        aria-labelledby="home-heading"
        className="relative isolate overflow-hidden rounded-3xl border border-white/[0.08] bg-surface/70 px-5 py-10 shadow-2xl shadow-black/30 sm:px-10 sm:py-14 lg:px-14"
      >
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 -z-20 bg-[radial-gradient(ellipse_75%_60%_at_50%_-15%,rgba(232,190,102,0.2),transparent_65%),radial-gradient(ellipse_45%_40%_at_100%_100%,rgba(76,96,168,0.22),transparent_70%)]"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 -z-10 opacity-[0.04] [background-image:linear-gradient(to_right,white_1px,transparent_1px),linear-gradient(to_bottom,white_1px,transparent_1px)] [background-size:56px_56px]"
        />

        <div className="relative max-w-3xl">
          <p className="inline-flex items-center gap-2 rounded-full border border-primary/20 bg-primary/[0.07] px-3 py-1 text-xs font-medium tracking-wide text-primary">
            <span aria-hidden="true" className="size-1.5 rounded-full bg-primary" />
            {messages.home.eyebrow}
          </p>
          <h1
            id="home-heading"
            className="mt-5 text-balance text-4xl leading-[1.2] font-semibold tracking-tight text-foreground sm:text-5xl lg:text-[3.4rem]"
          >
            {messages.home.heading}
          </h1>
          <p className="mt-5 max-w-2xl text-pretty text-base leading-8 text-muted-foreground sm:text-lg">
            {messages.home.intro}
          </p>

          <form
            action={`/${locale}/search`}
            method="get"
            role="search"
            className="mt-7 flex flex-col gap-2 sm:flex-row"
          >
            <div className="relative flex-1">
              <label htmlFor="home-search" className="sr-only">
                {messages.home.searchLabel}
              </label>
              <Search
                aria-hidden="true"
                className="pointer-events-none absolute start-3.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
              />
              <Input
                id="home-search"
                name="q"
                type="search"
                maxLength={200}
                autoComplete="off"
                placeholder={messages.home.searchPlaceholder}
                className="h-12 rounded-xl ps-10 text-base"
              />
            </div>
            <Button type="submit" size="lg" className="h-12 rounded-xl px-6">
              <Search aria-hidden="true" />
              {messages.home.searchSubmit}
            </Button>
          </form>

          <div className="mt-5 flex flex-wrap items-center gap-3">
            <Button
              asChild
              variant="outline"
              size="lg"
              className="border-white/12 bg-white/[0.03] text-foreground hover:bg-white/[0.07]"
            >
              <Link href={searchPath(locale, { kind: "movie" })}>
                <Film aria-hidden="true" />
                {messages.home.browseMovies}
              </Link>
            </Button>
            <Button
              asChild
              variant="outline"
              size="lg"
              className="border-white/12 bg-white/[0.03] text-foreground hover:bg-white/[0.07]"
            >
              <Link href={searchPath(locale, { kind: "tv_show" })}>
                <Tv aria-hidden="true" />
                {messages.home.browseTvShows}
              </Link>
            </Button>
          </div>

          <p className="mt-6 text-xs text-muted-foreground">{messages.home.heroAttribution}</p>
        </div>
      </section>

      <div className="mt-12 space-y-10">
        {catalogIsEmpty ? (
          <EmptyState
            testId="catalog-empty"
            icon={<Compass />}
            title={messages.home.emptyTitle}
            description={messages.home.emptyDescription}
            action={
              <Button asChild>
                <Link href={searchPath(locale)}>
                  <Compass aria-hidden="true" />
                  {messages.home.emptyAction}
                </Link>
              </Button>
            }
          />
        ) : (
          rails.map((rail) => (
            <TitleRail
              key={rail.id}
              id={rail.id}
              heading={rail.heading}
              viewAllHref={rail.viewAllHref}
              viewAllLabel={messages.common.viewAll}
              locale={locale}
              common={messages.common}
              home={messages.home}
              titles={rail.query.data?.items ?? []}
              isLoading={rail.query.isPending}
              isError={rail.query.isError}
              onRetry={() => void rail.query.refetch()}
            />
          ))
        )}
      </div>
    </div>
  );
}
