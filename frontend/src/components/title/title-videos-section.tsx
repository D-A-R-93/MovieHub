"use client";

import { CircleAlert, ExternalLink, Play, RefreshCw } from "lucide-react";

import { MediaImage } from "@/components/catalog/media-image";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { Locale, Messages } from "@/i18n/config";
import { useTitleVideos } from "@/lib/api/hooks";
import type { VideoItem } from "@/lib/api/schemas";
import { isAllowedTmdbImageUrl, youtubeVideoUrl } from "@/lib/url";

type TitleMessages = Pick<Messages, "common" | "title">;

type TitleVideosSectionProps = {
  locale: Locale;
  identifier: string;
  messages: TitleMessages;
};

type OfficialVideo = {
  video: VideoItem;
  url: string;
};

function VideoThumbnail({ video }: { video: VideoItem }) {
  if (isAllowedTmdbImageUrl(video.thumbnail_url)) {
    return (
      <MediaImage
        src={video.thumbnail_url}
        alt=""
        sizes="(min-width: 640px) 160px, 128px"
        className="aspect-video w-32 shrink-0 rounded-lg border border-white/10 sm:w-40"
      />
    );
  }

  return (
    <div
      aria-hidden="true"
      className="flex aspect-video w-32 shrink-0 items-center justify-center rounded-lg border border-white/10 bg-[radial-gradient(circle_at_30%_20%,oklch(0.84_0.11_83/16%),transparent_55%),linear-gradient(160deg,var(--surface-strong),var(--surface))] text-primary sm:w-40"
    >
      <Play className="size-6" />
    </div>
  );
}

export function TitleVideosSection({
  locale,
  identifier,
  messages,
}: TitleVideosSectionProps) {
  const query = useTitleVideos(locale, identifier);
  const officialVideos: OfficialVideo[] = (query.data?.items ?? []).flatMap(
    (video) => {
      if (!video.is_official) {
        return [];
      }
      const url = youtubeVideoUrl(video.provider, video.external_video_id);
      return url ? [{ video, url }] : [];
    },
  );

  return (
    <section aria-labelledby="title-videos-heading">
      <h2
        id="title-videos-heading"
        className="text-xl font-semibold tracking-tight text-foreground sm:text-2xl"
      >
        {messages.title.videosHeading}
      </h2>

      <div className="mt-5">
        {query.isPending ? (
          <div>
            <span role="status" className="sr-only">
              {messages.common.loading}
            </span>
            <ul aria-hidden="true" className="space-y-3">
              {Array.from({ length: 2 }, (_, index) => (
                <li
                  key={index}
                  className="flex gap-4 rounded-2xl border border-white/[0.06] p-3"
                >
                  <Skeleton className="aspect-video w-32 shrink-0 rounded-lg sm:w-40" />
                  <div className="flex-1 space-y-2 pt-1">
                    <Skeleton className="h-4 w-1/3" />
                    <Skeleton className="h-4 w-2/3" />
                    <Skeleton className="h-3 w-1/4" />
                  </div>
                </li>
              ))}
            </ul>
          </div>
        ) : query.isError ? (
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
        ) : officialVideos.length === 0 ? (
          <p className="text-sm leading-7 text-muted-foreground">
            {messages.title.noVideos}
          </p>
        ) : (
          <ul className="space-y-3">
            {officialVideos.map(({ video, url }) => (
              <li key={video.id}>
                <a
                  href={url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="group flex gap-4 rounded-2xl border border-white/[0.07] bg-white/[0.02] p-3 outline-none transition-colors hover:border-primary/30 hover:bg-white/[0.04] focus-visible:ring-2 focus-visible:ring-ring/60"
                >
                  <VideoThumbnail video={video} />
                  <div className="flex min-w-0 flex-1 flex-col justify-center gap-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant="success">{messages.title.officialVideo}</Badge>
                      <Badge variant="outline">{video.video_type}</Badge>
                      {video.language ? (
                        <Badge variant="secondary" dir="ltr">
                          {video.language}
                        </Badge>
                      ) : null}
                    </div>
                    <h3 className="line-clamp-2 text-sm font-semibold text-foreground transition-colors group-hover:text-primary sm:text-base">
                      {video.name ?? video.video_type}
                    </h3>
                    <span className="inline-flex items-center gap-1.5 text-xs font-medium text-primary">
                      {messages.title.openVideo}
                      <ExternalLink aria-hidden="true" className="size-3.5" />
                    </span>
                  </div>
                </a>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
