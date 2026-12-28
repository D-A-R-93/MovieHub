"use client";

import {
  CircleAlert,
  ExternalLink,
  RefreshCw,
  ShieldCheck,
  TvMinimalPlay,
} from "lucide-react";

import { MediaImage } from "@/components/catalog/media-image";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { Locale, Messages } from "@/i18n/config";
import { useTitleAvailability } from "@/lib/api/hooks";
import type {
  AvailabilityQuality,
  OfferType,
} from "@/lib/api/schemas";
import { safeHttpsUrl } from "@/lib/url";

type TitleMessages = Pick<Messages, "common" | "title">;

type TitleAvailabilitySectionProps = {
  locale: Locale;
  identifier: string;
  messages: TitleMessages;
};

function qualityLabel(
  quality: AvailabilityQuality,
  labels: Messages["title"]["qualityLabels"],
): string | null {
  if (quality === "unknown") {
    return null;
  }
  return labels[quality];
}

function offerLabel(
  offerType: OfferType,
  labels: Messages["title"]["offerTypeLabels"],
): string {
  return labels[offerType];
}

export function TitleAvailabilitySection({
  locale,
  identifier,
  messages,
}: TitleAvailabilitySectionProps) {
  const query = useTitleAvailability(locale, identifier);
  const { common, title: titleCopy } = messages;

  // Only policy-permitted offers with a clean HTTPS deep link become external
  // links. Anything else (unvalidated URL, non-playable policy) is suppressed
  // so the UI never opens an unsafe or disallowed destination.
  const offers =
    query.data?.items.flatMap((offer) => {
      if (!offer.playback.playable) {
        return [];
      }
      const href = safeHttpsUrl(offer.deep_link_url);
      if (href === null) {
        return [];
      }
      return [{ offer, href }];
    }) ?? [];

  return (
    <section
      aria-labelledby="title-watch-heading"
      data-testid="title-availability"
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

      <div className="mt-4">
        {query.isPending ? (
          <div>
            <span role="status" className="sr-only">
              {common.loading}
            </span>
            <ul aria-hidden="true" className="space-y-3">
              {Array.from({ length: 2 }, (_, index) => (
                <li key={index} className="space-y-2">
                  <Skeleton className="h-4 w-2/3" />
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
              <span>{titleCopy.availabilityError}</span>
            </p>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => void query.refetch()}
            >
              <RefreshCw aria-hidden="true" />
              {common.retry}
            </Button>
          </div>
        ) : offers.length === 0 ? (
          <div
            role="note"
            data-testid="playback-unavailable"
            className="rounded-xl border border-warning/25 bg-warning/[0.06] p-3.5"
          >
            <p className="text-sm font-medium text-warning">
              {titleCopy.watchUnavailableTitle}
            </p>
            <p className="mt-1.5 text-xs leading-6 text-muted-foreground">
              {titleCopy.watchUnavailableDescription}
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            {query.data?.region ? (
              <p
                data-testid="availability-region"
                className="text-xs text-muted-foreground"
              >
                {titleCopy.availabilityRegion.replace(
                  "{region}",
                  query.data.region,
                )}
              </p>
            ) : null}
            <ul data-testid="availability-list" className="space-y-3">
              {offers.map(({ offer, href }) => {
                const quality = qualityLabel(
                  offer.quality,
                  titleCopy.qualityLabels,
                );
                return (
                  <li
                    key={offer.id}
                    data-testid="availability-offer"
                    className="rounded-xl border border-white/[0.06] bg-black/10 px-3.5 py-3"
                  >
                    <div className="flex items-start gap-3">
                      <MediaImage
                        src={offer.provider.logo_url}
                        alt=""
                        sizes="36px"
                        className="size-9 shrink-0 rounded-lg border border-white/10"
                      />
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="min-w-0 truncate text-sm font-semibold text-foreground">
                            {offer.provider.name}
                          </span>
                          <Badge variant="secondary">
                            {offerLabel(offer.offer_type, titleCopy.offerTypeLabels)}
                          </Badge>
                          {quality ? (
                            <Badge variant="outline">
                              <span dir="ltr">{quality}</span>
                            </Badge>
                          ) : null}
                        </div>
                        <div className="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
                          <span dir="ltr">{offer.region}</span>
                          {offer.playback.watch_party_allowed ? (
                            <span className="inline-flex items-center gap-1 text-primary/90">
                              <ShieldCheck aria-hidden="true" className="size-3.5" />
                              {titleCopy.watchPartyEligible}
                            </span>
                          ) : null}
                        </div>
                        <a
                          href={href}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="mt-2 inline-flex items-center gap-1 rounded-sm text-xs font-medium text-primary outline-none transition-colors hover:text-primary/80 focus-visible:ring-2 focus-visible:ring-ring/60"
                        >
                          {titleCopy.openOnProvider.replace(
                            "{provider}",
                            offer.provider.name,
                          )}
                          <ExternalLink aria-hidden="true" className="size-3" />
                        </a>
                      </div>
                    </div>
                  </li>
                );
              })}
            </ul>
            <p className="text-xs leading-6 text-muted-foreground">
              {titleCopy.availabilityDisclaimer}
            </p>
          </div>
        )}
      </div>
    </section>
  );
}
