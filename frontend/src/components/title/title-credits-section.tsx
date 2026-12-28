"use client";

import Link from "next/link";
import { CircleAlert, Loader2, RefreshCw } from "lucide-react";

import { MediaImage } from "@/components/catalog/media-image";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { Locale, Messages } from "@/i18n/config";
import { useTitleCredits } from "@/lib/api/hooks";
import type { TitleCreditItem } from "@/lib/api/schemas";
import { personPath } from "@/lib/routes";

type TitleMessages = Pick<Messages, "common" | "title">;

type TitleCreditsSectionProps = {
  locale: Locale;
  identifier: string;
  messages: TitleMessages;
};

function CreditCard({
  item,
  locale,
}: {
  item: TitleCreditItem;
  locale: Locale;
}) {
  const secondary =
    item.credit_type === "cast"
      ? item.character_name
      : [item.job, item.department].filter(Boolean).join(" · ") || null;

  return (
    <li className="flex items-center gap-3 rounded-xl border border-white/[0.06] bg-white/[0.02] p-3">
      <MediaImage
        src={item.person.profile_url}
        alt=""
        sizes="48px"
        className="size-12 shrink-0 rounded-full border border-white/10"
      />
      <div className="min-w-0">
        <Link
          href={personPath(locale, item.person.slug || item.person.id)}
          className="line-clamp-1 rounded-sm text-sm font-medium text-foreground outline-none transition-colors hover:text-primary focus-visible:ring-2 focus-visible:ring-ring/60"
        >
          {item.person.name}
        </Link>
        {secondary ? (
          <p className="line-clamp-1 text-xs text-muted-foreground">{secondary}</p>
        ) : null}
      </div>
    </li>
  );
}

export function TitleCreditsSection({
  locale,
  identifier,
  messages,
}: TitleCreditsSectionProps) {
  const query = useTitleCredits(locale, identifier);
  const items = query.data?.pages.flatMap((page) => page.items) ?? [];
  const cast = items.filter((item) => item.credit_type === "cast");
  const crew = items.filter((item) => item.credit_type !== "cast");

  return (
    <section aria-labelledby="title-credits-heading">
      <h2
        id="title-credits-heading"
        className="text-xl font-semibold tracking-tight text-foreground sm:text-2xl"
      >
        {messages.title.creditsHeading}
      </h2>

      <div className="mt-5">
        {query.isPending ? (
          <div>
            <span role="status" className="sr-only">
              {messages.common.loading}
            </span>
            <ul
              aria-hidden="true"
              className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3"
            >
              {Array.from({ length: 6 }, (_, index) => (
                <li key={index} className="flex items-center gap-3 rounded-xl border border-white/[0.06] p-3">
                  <Skeleton className="size-12 shrink-0 rounded-full" />
                  <div className="flex-1 space-y-2">
                    <Skeleton className="h-3.5 w-2/3" />
                    <Skeleton className="h-3 w-1/2" />
                  </div>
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
              <span>{messages.title.errorDescription}</span>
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
            {messages.title.noCredits}
          </p>
        ) : (
          <div className="space-y-8">
            {cast.length > 0 ? (
              <div>
                <h3 className="text-sm font-semibold text-foreground/90">
                  {messages.title.castHeading}
                </h3>
                <ul className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  {cast.map((item) => (
                    <CreditCard key={item.id} item={item} locale={locale} />
                  ))}
                </ul>
              </div>
            ) : null}

            {crew.length > 0 ? (
              <div>
                <h3 className="text-sm font-semibold text-foreground/90">
                  {messages.title.crewHeading}
                </h3>
                <ul className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  {crew.map((item) => (
                    <CreditCard key={item.id} item={item} locale={locale} />
                  ))}
                </ul>
              </div>
            ) : null}

            {query.isFetchNextPageError ? (
              <div
                role="alert"
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm"
              >
                <p>{messages.title.errorDescription}</p>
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
              <div className="flex justify-center">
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
                    : messages.title.loadMoreCredits}
                </Button>
              </div>
            ) : null}
          </div>
        )}
      </div>
    </section>
  );
}
