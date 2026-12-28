import type { Locale } from "@/i18n/config";

export function titlePath(locale: Locale, identifier: string): string {
  return `/${locale}/titles/${encodeURIComponent(identifier)}`;
}

export function personPath(locale: Locale, identifier: string): string {
  return `/${locale}/people/${encodeURIComponent(identifier)}`;
}

export function statusPath(locale: Locale): string {
  return `/${locale}/status`;
}

export function searchPath(
  locale: Locale,
  query?: Record<string, string | number | null | undefined>,
): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value === null || value === undefined) {
      continue;
    }
    const serialized = String(value);
    if (serialized === "") {
      continue;
    }
    params.set(key, serialized);
  }
  const queryString = params.toString();
  return `/${locale}/search${queryString ? `?${queryString}` : ""}`;
}

export function localeSwitchPath(pathname: string, alternate: Locale): string {
  const segments = pathname.split("/");
  if (segments[1] === "fa" || segments[1] === "en") {
    segments[1] = alternate;
    return segments.join("/") || `/${alternate}`;
  }
  return `/${alternate}`;
}
