export function isAllowedTmdbImageUrl(
  value: string | null | undefined,
): value is string {
  if (!value) {
    return false;
  }
  try {
    const url = new URL(value);
    return (
      url.protocol === "https:" &&
      url.hostname === "image.tmdb.org" &&
      url.pathname.startsWith("/t/p/")
    );
  } catch {
    return false;
  }
}

export function safeExternalUrl(value: string | null | undefined): string | null {
  if (!value) {
    return null;
  }
  try {
    const url = new URL(value);
    if (url.protocol !== "https:" && url.protocol !== "http:") {
      return null;
    }
    return url.toString();
  } catch {
    return null;
  }
}

export function safeHttpsUrl(value: string | null | undefined): string | null {
  if (!value) {
    return null;
  }
  try {
    const url = new URL(value);
    if (url.protocol !== "https:") {
      return null;
    }
    return url.toString();
  } catch {
    return null;
  }
}

export function youtubeVideoUrl(provider: string, externalVideoId: string): string | null {
  if (provider.toLowerCase() !== "youtube") {
    return null;
  }
  if (!/^[A-Za-z0-9_-]{1,64}$/.test(externalVideoId)) {
    return null;
  }
  return `https://www.youtube.com/watch?v=${externalVideoId}`;
}
