import Link from "next/link";

import { MediaImage } from "@/components/catalog/media-image";
import { Skeleton } from "@/components/ui/skeleton";
import type { Locale } from "@/i18n/config";
import type { PersonSummary } from "@/lib/api/schemas";
import { personPath } from "@/lib/routes";

type PersonCardProps = {
  person: PersonSummary;
  locale: Locale;
};

export function PersonCard({ person, locale }: PersonCardProps) {
  return (
    <article data-testid="person-card" className="group">
      <Link
        href={personPath(locale, person.slug || person.id)}
        className="block rounded-xl outline-none focus-visible:ring-2 focus-visible:ring-ring/60 focus-visible:ring-offset-2 focus-visible:ring-offset-background"
      >
        <MediaImage
          src={person.profile_url}
          alt=""
          sizes="(min-width: 1024px) 180px, (min-width: 640px) 160px, 140px"
          className="aspect-[2/3] w-full rounded-xl border border-white/[0.06] shadow-lg shadow-black/20 transition duration-300 group-hover:-translate-y-1 group-hover:border-primary/30 group-hover:shadow-black/40"
        />
        <div className="mt-2.5 space-y-1">
          <h3 className="line-clamp-2 text-sm leading-6 font-semibold text-foreground transition-colors group-hover:text-primary">
            {person.name}
          </h3>
          {person.known_for_department ? (
            <p className="text-xs text-muted-foreground">{person.known_for_department}</p>
          ) : null}
        </div>
      </Link>
    </article>
  );
}

export function PersonCardSkeleton() {
  return (
    <div aria-hidden="true" className="space-y-2.5">
      <Skeleton className="aspect-[2/3] w-full rounded-xl" />
      <Skeleton className="h-4 w-4/5" />
      <Skeleton className="h-3 w-1/3" />
    </div>
  );
}
