import en from "@/messages/en.json";
import fa from "@/messages/fa.json";

export const locales = ["fa", "en"] as const;

export type Locale = (typeof locales)[number];
export type Direction = "rtl" | "ltr";
export type Messages = typeof en;

export const defaultLocale: Locale = "fa";

const messagesByLocale: Record<Locale, Messages> = { fa, en };
const directionsByLocale: Record<Locale, Direction> = { fa: "rtl", en: "ltr" };

export function isLocale(value: string): value is Locale {
  return (locales as readonly string[]).includes(value);
}

export function getMessages(locale: Locale): Messages {
  return messagesByLocale[locale];
}

export function getDirection(locale: Locale): Direction {
  return directionsByLocale[locale];
}

export function getAlternateLocale(locale: Locale): Locale {
  return locale === "fa" ? "en" : "fa";
}
