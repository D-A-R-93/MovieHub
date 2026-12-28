import type { Locale } from "@/i18n/config";

export function intlLocale(locale: Locale): string {
  return locale === "fa" ? "fa-IR" : "en-US";
}

export function formatNumber(
  value: number,
  locale: Locale,
  options?: Intl.NumberFormatOptions,
): string {
  if (!Number.isFinite(value)) {
    return "—";
  }
  return new Intl.NumberFormat(intlLocale(locale), options).format(value);
}

export function formatRating(value: number, locale: Locale): string {
  return formatNumber(value, locale, {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  });
}

export function formatVoteCount(value: number, locale: Locale): string {
  return formatNumber(value, locale, { maximumFractionDigits: 0 });
}

export function formatYear(value: string | null | undefined, locale: Locale): string | null {
  if (!value) {
    return null;
  }
  const match = /^(\d{4})/.exec(value);
  const year = match?.[1];
  if (!year) {
    return null;
  }
  return formatNumber(Number(year), locale, { useGrouping: false });
}

export function formatDate(value: string | null | undefined, locale: Locale): string | null {
  if (!value) {
    return null;
  }
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(value);
  const year = match?.[1];
  const month = match?.[2];
  const day = match?.[3];
  if (!year || !month || !day) {
    return null;
  }

  const parsed = new Date(`${year}-${month}-${day}T00:00:00Z`);
  if (Number.isNaN(parsed.getTime())) {
    return null;
  }

  return new Intl.DateTimeFormat(
    locale === "fa" ? "fa-IR-u-ca-gregory" : "en-US",
    { year: "numeric", month: "long", day: "numeric", timeZone: "UTC" },
  ).format(parsed);
}

export function interpolate(
  template: string,
  values: Record<string, string | number>,
): string {
  return template.replace(/\{(\w+)\}/g, (match, key: string) => {
    const value = values[key];
    return value === undefined ? match : String(value);
  });
}

export function formatRuntime(
  minutes: number | null | undefined,
  locale: Locale,
  template: string,
): string | null {
  if (minutes === null || minutes === undefined || minutes <= 0) {
    return null;
  }
  return interpolate(template, {
    minutes: formatNumber(minutes, locale, { maximumFractionDigits: 0 }),
  });
}
