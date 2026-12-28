import { expect, test } from "@playwright/test";

test("root redirects to the default Persian locale", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveURL(/\/fa$/);
  await expect(page.locator("html")).toHaveAttribute("lang", "fa");
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
});

test("Persian route is RTL and reports live readiness", async ({ page, request }) => {
  await page.goto("/fa");

  await expect(page.locator("html")).toHaveAttribute("lang", "fa");
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("زیرساخت");
  await expect(page.getByTestId("readiness-state")).toHaveAttribute("data-state", "ready", {
    timeout: 15_000,
  });
  await expect(page.getByTestId("check-database")).toHaveAttribute("data-state", "ok");
  await expect(page.getByTestId("check-redis")).toHaveAttribute("data-state", "ok");

  const response = await request.get("/health/ready");
  expect(response.status()).toBe(200);
  expect(await response.json()).toEqual({
    status: "ready",
    checks: { database: "ok", redis: "ok" },
  });
});

test("English route is LTR and can switch back to Persian", async ({ page }) => {
  await page.goto("/en");

  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(page.locator("html")).toHaveAttribute("dir", "ltr");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("MovieHub");
  await expect(page.getByTestId("readiness-state")).toHaveAttribute("data-state", "ready", {
    timeout: 15_000,
  });

  await page.getByRole("link", { name: "فارسی" }).click();
  await expect(page).toHaveURL(/\/fa$/);
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
});
