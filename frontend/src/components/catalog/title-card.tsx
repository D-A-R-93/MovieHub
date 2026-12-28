import Link from "next/link";
import { Star } from "lucide-react";

import { MediaImage } from "@/components/catalog/media-image";
import { Skeleton } from "@/components/ui/skeleton";
import type { Locale, Messages } from "@/i18n/config";
import type { TitleSummary } from "@/lib/api/schemas";
import { formatRating, formatYear } from "@/lib/format";
import { titlePath } from "@/lib/routes";

type TitleCardProps = {
  title: TitleSummary;
  locale: Locale;
  common: Messages["common"];
  priority?: boolean;
};

export function TitleCard({ title, locale, common, priority = false }: TitleCardProps) {
  const year = formatYear(title.first_release_date, locale);
  const kindLabel = title.kind === "movie" ? common.movie : common.tvShow;
  const showRating = title.vote_count > 0;
  const href = titlePath(locale, title.slug || title.id);

  return (
    <article data-testid="title-card" className="group">
      <Link
        href={href}
        className="block rounded-xl outline-none focus-visible:ring-2 focus-visible:ring-ring/60 focus-visible:ring-offset-2 focus-visible:ring-offset-background"
      >
        <MediaImage
          src={title.poster_url}
          alt=""
          sizes="(min-width: 1024px) 200px, (min-width: 640px) 168px, 144px"
          priority={priority}
          className="aspect-[2/3] w-full rounded-xl border border-white/[0.06] shadow-lg shadow-black/20 transition duration-300 group-hover:-translate-y-1 group-hover:border-primary/30 group-hover:shadow-black/40"
        />
        <div className="mt-2.5 space-y-1">
          <h3 className="line-clamp-2 text-sm leading-6 font-semibold text-foreground transition-colors group-hover:text-primary">
            {title.title}
          </h3>
          <p className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-muted-foreground">
            {year ? <span>{year}</span> : null}
            <span>{kindLabel}</span>
            {showRating ? (
              <span className="inline-flex items-center gap-1">
                <Star aria-hidden="true" className="size-3 fill-primary text-primary" />
                <span>
                  <span className="sr-only">{common.rating}: </span>
                  {formatRating(title.vote_average, locale)}
                </span>
              </span>
            ) : null}
          </p>
        </div>
      </Link>
    </article>
  );
}

export function TitleCardSkeleton() {
  return (
    <div aria-hidden="true" className="space-y-2.5">
      <Skeleton className="aspect-[2/3] w-full rounded-xl" />
      <Skeleton className="h-4 w-4/5" />
      <Skeleton className="h-3 w-1/2" />
    </div>
  );
}
