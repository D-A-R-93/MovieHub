import Link from "next/link";
import { ArrowRight } from "lucide-react";

import { TitleCard, TitleCardSkeleton } from "@/components/catalog/title-card";
import { Button } from "@/components/ui/button";
import type { Locale, Messages } from "@/i18n/config";
import type { TitleSummary } from "@/lib/api/schemas";

type TitleRailProps = {
  id: string;
  heading: string;
  viewAllHref: string;
  viewAllLabel: string;
  locale: Locale;
  common: Messages["common"];
  home: Messages["home"];
  titles: TitleSummary[];
  isLoading: boolean;
  isError: boolean;
  onRetry: () => void;
};

const SKELETON_COUNT = 6;

export function TitleRail({
  id,
  heading,
  viewAllHref,
  viewAllLabel,
  locale,
  common,
  home,
  titles,
  isLoading,
  isError,
  onRetry,
}: TitleRailProps) {
  const headingId = `rail-${id}`;

  return (
    <section aria-labelledby={headingId} data-testid={`rail-${id}`} className="space-y-4">
      <div className="flex items-end justify-between gap-4">
        <h2 id={headingId} className="text-xl font-semibold tracking-tight text-foreground sm:text-2xl">
          {heading}
        </h2>
        <Link
          href={viewAllHref}
          className="inline-flex shrink-0 items-center gap-1.5 rounded-md text-sm font-medium text-primary outline-none transition-colors hover:text-primary/80 focus-visible:ring-2 focus-visible:ring-ring/60"
        >
          {viewAllLabel}
          <ArrowRight aria-hidden="true" className="size-4 rtl:rotate-180" />
        </Link>
      </div>

      {isLoading ? (
        <>
          <span role="status" className="sr-only">
            {common.loading}
          </span>
          <ul aria-hidden="true" className="scrollbar-subtle -mx-1 flex gap-4 overflow-x-auto px-1 pb-3">
            {Array.from({ length: SKELETON_COUNT }, (_, index) => (
              <li key={index} className="w-[144px] shrink-0 sm:w-[168px]">
                <TitleCardSkeleton />
              </li>
            ))}
          </ul>
        </>
      ) : isError ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm">
          <p>{home.railError}</p>
          <Button type="button" variant="outline" size="sm" onClick={onRetry}>
            {common.retry}
          </Button>
        </div>
      ) : titles.length === 0 ? (
        <p className="rounded-xl border border-dashed border-white/12 px-4 py-6 text-sm text-muted-foreground">
          {home.railEmpty}
        </p>
      ) : (
        <ul className="scrollbar-subtle -mx-1 flex snap-x snap-mandatory gap-4 overflow-x-auto px-1 pb-3">
          {titles.map((title) => (
            <li key={title.id} className="w-[144px] shrink-0 snap-start sm:w-[168px]">
              <TitleCard title={title} locale={locale} common={common} />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
