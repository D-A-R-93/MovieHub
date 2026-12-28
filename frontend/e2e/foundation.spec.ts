import { expect, test } from "@playwright/test";

import {
  waitForCatalogSettled,
  waitForSearchSettled,
} from "./helpers";

const TMDB_ATTRIBUTION =
  "This product uses the TMDB API but is not endorsed or certified by TMDB.";

test("root redirects to the default Persian locale", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveURL(/\/fa$/);
  await expect(page.locator("html")).toHaveAttribute("lang", "fa");
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
});

test("Persian home renders the localized shell and an honest catalog state", async ({
  page,
}) => {
  await page.goto("/fa");

  await expect(page.locator("html")).toHaveAttribute("lang", "fa");
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await expect(page.getByRole("heading", { level: 1 })).toHaveCount(1);
  await expect(page.getByRole("heading", { level: 1 })).toContainText(
    "داستان بعدی‌ات را روی پرده پیدا کن",
  );

  await expect(page.getByRole("banner")).toBeVisible();
  await expect(page.getByRole("main")).toBeVisible();
  await expect(page.getByRole("contentinfo")).toBeVisible();
  await expect(
    page.getByRole("navigation", { name: "ناوبری اصلی" }),
  ).toBeVisible();
  await expect(
    page.locator('a[href="#main-content"]', {
      hasText: "رفتن به محتوای اصلی",
    }),
  ).toBeAttached();
  await expect(
    page.getByRole("contentinfo").getByText(TMDB_ATTRIBUTION, { exact: true }),
  ).toBeVisible();

  await waitForCatalogSettled(page);
  if (await page.getByTestId("catalog-empty").count()) {
    await expect(page.getByTestId("title-card")).toHaveCount(0);
    await expect(page.getByTestId("rail-popular-movies")).toHaveCount(0);
  } else {
    await expect(page.getByTestId("title-card").first()).toBeVisible();
    await expect(page.getByTestId("rail-popular-movies")).toBeVisible();
    await expect(page.getByTestId("catalog-empty")).toHaveCount(0);
  }

  const switchLink = page.getByRole("link", { name: "تغییر زبان به انگلیسی" });
  await expect(switchLink).toHaveAttribute("href", "/en");
  await expect(switchLink).toHaveAttribute("lang", "en");
  await expect(switchLink).toHaveAttribute("dir", "ltr");
});

test("English home is LTR, shows attribution, and switches to Persian", async ({
  page,
}) => {
  await page.goto("/en");

  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(page.locator("html")).toHaveAttribute("dir", "ltr");
  await expect(page.getByRole("heading", { level: 1 })).toContainText(
    "Find your next story on screen",
  );
  await expect(
    page.getByRole("contentinfo").getByText(TMDB_ATTRIBUTION, { exact: true }),
  ).toBeVisible();
  await waitForCatalogSettled(page);
  if (await page.getByTestId("catalog-empty").count()) {
    await expect(page.getByTestId("title-card")).toHaveCount(0);
  } else {
    await expect(page.getByTestId("title-card").first()).toBeVisible();
    await expect(page.getByTestId("catalog-empty")).toHaveCount(0);
  }

  const switchLink = page.getByRole("link", { name: "Switch language to Persian" });
  await expect(switchLink).toHaveAttribute("href", "/fa");
  await switchLink.click();

  await expect(page).toHaveURL(/\/fa$/);
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await expect(page.getByRole("heading", { level: 1 })).toContainText(
    "داستان بعدی‌ات را روی پرده پیدا کن",
  );
});

test("home quick search submits the query to the localized search page", async ({
  page,
}) => {
  await page.goto("/en");

  const heroSearch = page.getByRole("search");
  await heroSearch
    .getByRole("searchbox", { name: "Search movies and TV series" })
    .fill("dune");
  await heroSearch.getByRole("button", { name: "Search" }).click();

  await expect(page).toHaveURL(/\/en\/search\?q=dune$/);
  await expect(
    page.getByRole("heading", { level: 1, name: "Search and discover" }),
  ).toBeVisible();
  await waitForSearchSettled(page);
  if (await page.getByTestId("search-empty").count()) {
    await expect(page.getByTestId("search-empty")).toContainText("No titles found");
  } else {
    await expect(page.getByTestId("title-card").first()).toBeVisible();
    await expect(page.getByTestId("search-empty")).toHaveCount(0);
  }
});

test("status diagnostics page reports live readiness through the public origin", async ({
  page,
  request,
}) => {
  await page.goto("/fa/status");

  await expect(page.getByRole("heading", { level: 1 })).toContainText(
    "آمادگی سرویس‌ها",
  );
  await expect(page.getByTestId("readiness-state")).toHaveAttribute(
    "data-state",
    "ready",
    { timeout: 20_000 },
  );
  await expect(page.getByTestId("check-database")).toHaveAttribute("data-state", "ok");
  await expect(page.getByTestId("check-redis")).toHaveAttribute("data-state", "ok");

  const response = await request.get("/health/ready");
  expect(response.status()).toBe(200);
  expect(await response.json()).toEqual({
    status: "ready",
    checks: { database: "ok", redis: "ok" },
  });

  await page.goto("/en/status");
  await expect(page.getByRole("heading", { level: 1 })).toContainText(
    "Service readiness",
  );
  await expect(page.getByTestId("readiness-state")).toHaveAttribute(
    "data-state",
    "ready",
    { timeout: 20_000 },
  );
  await expect(page.locator("html")).toHaveAttribute("dir", "ltr");
});
