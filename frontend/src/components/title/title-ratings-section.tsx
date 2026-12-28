"use client";

import { CircleAlert, ExternalLink, RefreshCw } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { Locale, Messages } from "@/i18n/config";
import { useTitleExternalRatings } from "@/lib/api/hooks";
import { formatNumber, formatVoteCount } from "@/lib/format";
import { safeExternalUrl } from "@/lib/url";

type TitleMessages = Pick<Messages, "common" | "title">;

type TitleRatingsSectionProps = {
  locale: Locale;
  identifier: string;
  messages: TitleMessages;
};

export function TitleRatingsSection({
  locale,
  identifier,
  messages,
}: TitleRatingsSectionProps) {
  const query = useTitleExternalRatings(locale, identifier);
  const items = query.data?.items ?? [];

  return (
    <section
      aria-labelledby="title-ratings-heading"
      className="rounded-2xl border border-white/[0.07] bg-white/[0.025] p-5"
    >
      <h2
        id="title-ratings-heading"
        className="text-base font-semibold text-foreground"
      >
        {messages.title.externalRatingsHeading}
      </h2>

      <div className="mt-4">
        {query.isPending ? (
          <div>
            <span role="status" className="sr-only">
              {messages.common.loading}
            </span>
            <ul aria-hidden="true" className="space-y-3">
              {Array.from({ length: 2 }, (_, index) => (
                <li key={index} className="space-y-2">
                  <Skeleton className="h-4 w-1/3" />
                  <Skeleton className="h-3 w-1/2" />
                </li>
              ))}
            </ul>
          </div>
        ) : query.isError ? (
          <div
            role="alert"
            className="space-y-3 rounded-xl border border-destructive/30 bg-destructive/10 px-3 py-3 text-xs"
          >
            <p className="flex items-start gap-2">
              <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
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
            {messages.title.noExternalRatings}
          </p>
        ) : (
          <ul className="space-y-3">
            {items.map((item) => {
              const sourceUrl = safeExternalUrl(item.source_url);
              return (
                <li
                  key={`${item.provider}-${item.source_url ?? item.fetched_at}`}
                  className="rounded-xl border border-white/[0.06] bg-black/10 px-3.5 py-3"
                >
                  <div className="flex items-center justify-between gap-3">
                    <span
                      dir="ltr"
                      className="text-xs font-semibold tracking-wide text-foreground/85 uppercase"
                    >
                      {item.provider.replaceAll("_", " ")}
                    </span>
                    <span className="text-sm font-semibold text-foreground" dir="ltr">
                      {formatNumber(item.score, locale, { maximumFractionDigits: 1 })}
                      <span className="text-muted-foreground">
                        {" / "}
                        {formatNumber(item.max_score, locale, {
                          maximumFractionDigits: 1,
                        })}
                      </span>
                    </span>
                  </div>
                  <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
                    {item.vote_count !== null ? (
                      <span>
                        {formatVoteCount(item.vote_count, locale)} {messages.common.votes}
                      </span>
                    ) : null}
                    {sourceUrl ? (
                      <a
                        href={sourceUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 rounded-sm font-medium text-primary outline-none transition-colors hover:text-primary/80 focus-visible:ring-2 focus-visible:ring-ring/60"
                      >
                        {messages.title.sourceLink}
                        <ExternalLink aria-hidden="true" className="size-3" />
                      </a>
                    ) : null}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </section>
  );
}
