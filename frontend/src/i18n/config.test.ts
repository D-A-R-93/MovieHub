import { describe, expect, it } from "vitest";

import {
  defaultLocale,
  getAlternateLocale,
  getDirection,
  getMessages,
  isLocale,
  locales,
} from "@/i18n/config";

describe("i18n configuration", () => {
  it("defaults to Persian and supports Persian and English", () => {
    expect(defaultLocale).toBe("fa");
    expect(locales).toEqual(["fa", "en"]);
    expect(isLocale("fa")).toBe(true);
    expect(isLocale("en")).toBe(true);
    expect(isLocale("de")).toBe(false);
    expect(isLocale("")).toBe(false);
  });

  it("maps locales to document direction", () => {
    expect(getDirection("fa")).toBe("rtl");
    expect(getDirection("en")).toBe("ltr");
  });

  it("keeps both message catalogs structurally aligned", () => {
    const fa = getMessages("fa");
    const en = getMessages("en");

    expect(Object.keys(fa).sort()).toEqual(Object.keys(en).sort());
    expect(Object.keys(fa.status).sort()).toEqual(Object.keys(en.status).sort());
    expect(Object.keys(fa.foundation).sort()).toEqual(Object.keys(en.foundation).sort());
    expect(fa.foundation.items).toHaveLength(en.foundation.items.length);
    expect(fa.localeSwitchLabel).toBe("English");
    expect(en.localeSwitchLabel).toBe("فارسی");
  });

  it("switches to the alternate locale", () => {
    expect(getAlternateLocale("fa")).toBe("en");
    expect(getAlternateLocale("en")).toBe("fa");
  });
});
