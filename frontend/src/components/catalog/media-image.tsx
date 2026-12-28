import Image from "next/image";
import { ImageOff } from "lucide-react";

import { isAllowedTmdbImageUrl } from "@/lib/url";
import { cn } from "@/lib/utils";

type MediaImageProps = {
  src: string | null | undefined;
  alt: string;
  sizes: string;
  className?: string;
  imageClassName?: string;
  priority?: boolean;
};

export function MediaImage({
  src,
  alt,
  sizes,
  className,
  imageClassName,
  priority = false,
}: MediaImageProps) {
  const allowedSrc = isAllowedTmdbImageUrl(src) ? src : null;
  const decorative = alt === "";

  return (
    <div className={cn("relative overflow-hidden bg-surface-strong", className)}>
      {allowedSrc ? (
        <Image
          src={allowedSrc}
          alt={alt}
          fill
          unoptimized
          sizes={sizes}
          priority={priority}
          className={cn("object-cover", imageClassName)}
        />
      ) : (
        <div
          {...(decorative ? { "aria-hidden": true } : { role: "img", "aria-label": alt })}
          className="flex size-full items-center justify-center bg-[radial-gradient(circle_at_30%_20%,oklch(0.84_0.11_83/14%),transparent_55%),linear-gradient(160deg,var(--surface-strong),var(--surface))]"
        >
          <ImageOff aria-hidden="true" className="size-6 text-muted-foreground/50" />
        </div>
      )}
    </div>
  );
}
