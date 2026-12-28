import { describe, expect, it } from "vitest";

import {
  defaultLocale,
  getAlternateLocale,
  getDirection,
  getMessages,
  isLocale,
  locales,
} from "@/i18n/config";

function collectShapeDifferences(
  left: unknown,
  right: unknown,
  path = "root",
): string[] {
  if (typeof left === "string" && typeof right === "string") {
    return left.trim().length > 0 && right.trim().length > 0
      ? []
      : [`${path}: empty translation`];
  }

  if (
    left === null ||
    right === null ||
    typeof left !== "object" ||
    typeof right !== "object" ||
    Array.isArray(left) ||
    Array.isArray(right)
  ) {
    return [path];
  }

  const leftRecord = left as Record<string, unknown>;
  const rightRecord = right as Record<string, unknown>;
  const leftKeys = Object.keys(leftRecord).sort();
  const rightKeys = Object.keys(rightRecord).sort();

  const differences: string[] = [];
  if (leftKeys.join(",") !== rightKeys.join(",")) {
    differences.push(`${path}: keys differ (${leftKeys.join(",")} vs ${rightKeys.join(",")})`);
    return differences;
  }

  for (const key of leftKeys) {
    differences.push(
      ...collectShapeDifferences(leftRecord[key], rightRecord[key], `${path}.${key}`),
    );
  }

  return differences;
}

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

    expect(collectShapeDifferences(fa, en)).toEqual([]);
    expect(fa.localeSwitchLabel).toBe("English");
    expect(en.localeSwitchLabel).toBe("فارسی");
  });

  it("keeps the required TMDB attribution verbatim in both locales", () => {
    const expected =
      "This product uses the TMDB API but is not endorsed or certified by TMDB.";

    expect(getMessages("fa").footer.attribution).toBe(expected);
    expect(getMessages("en").footer.attribution).toBe(expected);
  });

  it("switches to the alternate locale", () => {
    expect(getAlternateLocale("fa")).toBe("en");
    expect(getAlternateLocale("en")).toBe("fa");
  });
});
