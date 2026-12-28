import { expect, test, type Page } from "@playwright/test";

import {
  waitForPeopleSettled,
  waitForSearchSettled,
} from "./helpers";

async function expectNoHorizontalOverflow(page: Page) {
  const overflow = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    innerWidth: window.innerWidth,
  }));
  expect(overflow.scrollWidth).toBeLessThanOrEqual(overflow.innerWidth + 1);
}

test("browse view labels every control and shows an honest catalog state", async ({
  page,
}) => {
  await page.goto("/en/search");

  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(page.locator("html")).toHaveAttribute("dir", "ltr");
  await expect(page.getByRole("heading", { level: 1 })).toHaveCount(1);
  await expect(page.getByRole("heading", { level: 1 })).toContainText(
    "Search and discover",
  );
  await expect(page.getByRole("banner")).toBeVisible();
  await expect(page.getByRole("main")).toBeVisible();
  await expect(page.getByRole("contentinfo")).toBeVisible();

  await expect(page.getByRole("radio", { name: "Titles" })).toBeChecked();
  await expect(page.getByRole("radio", { name: "People" })).not.toBeChecked();
  await expect(page.getByLabel("Search query")).toBeVisible();
  await expect(page.getByLabel("Type")).toBeVisible();
  await expect(page.getByLabel("Genre")).toBeVisible();
  await expect(page.getByLabel("Year from")).toBeVisible();
  await expect(page.getByLabel("Year to")).toBeVisible();
  await expect(page.getByLabel("Minimum rating")).toBeVisible();
  await expect(page.getByLabel("Original language")).toBeVisible();
  await expect(page.getByLabel("Sort by")).toBeVisible();

  await waitForSearchSettled(page);
  const empty = page.getByTestId("search-empty");
  if (await empty.count()) {
    await expect(empty).toContainText("No titles in this view yet");
    await expect(empty).toContainText(
      "The catalog has no titles matching these criteria. Once catalog sync runs, results will appear here.",
    );
    await expect(empty.getByRole("button")).toHaveCount(0);
  } else {
    await expect(page.getByTestId("title-card").first()).toBeVisible();
    await expect(empty).toHaveCount(0);
  }
  await expect(page.getByTestId("search-invalid-filters")).toHaveCount(0);
});

test("submitting a query updates the URL and renders an honest result state", async ({
  page,
}) => {
  await page.goto("/en/search");
  await waitForSearchSettled(page);

  await page.getByLabel("Search query").fill("matrix");
  await page.getByRole("button", { name: "Search" }).first().click();

  await expect(page).toHaveURL(/\/en\/search\?q=matrix$/);
  await waitForSearchSettled(page);
  if (await page.getByTestId("search-empty").count()) {
    await expect(page.getByTestId("search-empty")).toContainText("No titles found");
    await expect(page.getByTestId("search-empty")).toContainText(
      "Try a different spelling",
    );
  } else {
    await expect(page.getByTestId("title-card").first()).toBeVisible();
    await expect(page.getByTestId("search-empty")).toHaveCount(0);
  }
});

test("invalid filters typed in the form block navigation with clear messages", async ({
  page,
}) => {
  await page.goto("/en/search");
  await waitForSearchSettled(page);

  await page.getByLabel("Year from").fill("2020");
  await page.getByLabel("Year to").fill("2010");
  await page.getByRole("button", { name: "Search" }).first().click();

  const alert = page.getByTestId("search-invalid-filters");
  await expect(alert).toBeVisible();
  await expect(alert).toContainText("Those filters are not valid");
  await expect(alert).toContainText(
    "The starting year must be less than or equal to the ending year.",
  );
  await expect(page).toHaveURL(/\/en\/search$/);
});

test("invalid filter values in the URL show an alert and suppress result fetching", async ({
  page,
}) => {
  await page.goto("/en/search?year_from=2020&year_to=2010&language=en-US&min_rating=11");

  const alert = page.getByTestId("search-invalid-filters");
  await expect(alert).toBeVisible();
  await expect(alert).toContainText(
    "The starting year must be less than or equal to the ending year.",
  );
  await expect(alert).toContainText(
    "Use a 2 to 10 letter language code such as en or fa.",
  );
  await expect(alert).toContainText("Choose a rating between 0 and 10.");

  await expect(page.getByTestId("search-empty")).toHaveCount(0);
  await expect(page.getByTestId("catalog-error")).toHaveCount(0);
  await expect(
    page.getByRole("heading", { level: 2, name: "Browse the catalog" }),
  ).toHaveCount(0);
});

test("valid URL filters populate the form and Reset all clears them", async ({
  page,
}) => {
  await page.goto(
    "/en/search?kind=movie&genre=sci-fi&year_from=1999&year_to=2003&min_rating=7&language=en&sort=rating",
  );

  await waitForSearchSettled(page);
  await expect(page.getByTestId("search-invalid-filters")).toHaveCount(0);
  await expect(page.getByLabel("Type")).toHaveValue("movie");
  await expect(page.getByLabel("Genre")).toHaveValue("sci-fi");
  await expect(page.getByLabel("Year from")).toHaveValue("1999");
  await expect(page.getByLabel("Year to")).toHaveValue("2003");
  await expect(page.getByLabel("Minimum rating")).toHaveValue("7");
  await expect(page.getByLabel("Original language")).toHaveValue("en");
  await expect(page.getByLabel("Sort by")).toHaveValue("rating");

  await page.getByRole("button", { name: "Reset all" }).first().click();

  await expect(page).toHaveURL(/\/en\/search$/);
  await expect(page.getByLabel("Type")).toHaveValue("");
  await expect(page.getByLabel("Genre")).toHaveValue("");
  await expect(page.getByLabel("Year from")).toHaveValue("");
  await expect(page.getByLabel("Year to")).toHaveValue("");
  await expect(page.getByLabel("Minimum rating")).toHaveValue("");
  await expect(page.getByLabel("Original language")).toHaveValue("");
  await expect(page.getByLabel("Sort by")).toHaveValue("popularity");
});

test("people scope asks for a name, then runs a people search", async ({ page }) => {
  await page.goto("/en/search?type=people");

  await expect(page.getByRole("radio", { name: "People" })).toBeChecked();
  await expect(page.getByLabel("Type")).toHaveCount(0);
  await expect(page.getByTestId("people-query-empty")).toBeVisible();
  await expect(page.getByTestId("people-query-empty")).toContainText(
    "Enter a name to find actors, directors, and crew.",
  );

  await page.getByLabel("Search query").fill("nolan");
  await page.getByRole("button", { name: "Search" }).first().click();

  await expect(page).toHaveURL(/\/en\/search\?type=people&q=nolan$/);
  await waitForPeopleSettled(page);
  if (await page.getByTestId("people-empty").count()) {
    await expect(page.getByTestId("people-empty")).toContainText("No people found");
  } else {
    await expect(page.getByTestId("person-card").first()).toBeVisible();
    await expect(page.getByTestId("people-empty")).toHaveCount(0);
  }
  await expect(
    page.getByRole("heading", { level: 2, name: "People" }),
  ).toBeVisible();
});

test("switching the scope control updates the URL", async ({ page }) => {
  await page.goto("/en/search");
  await waitForSearchSettled(page);

  // The styled radio control is a visually hidden input inside its label, so
  // activate it the way a user would: by clicking the visible label text.
  await page.getByText("People", { exact: true }).click();

  await expect(page).toHaveURL(/\/en\/search\?type=people$/);
  await expect(page.getByTestId("people-query-empty")).toBeVisible();
});

test("locale switch on a filtered page preserves the path and query", async ({
  page,
}) => {
  await page.goto("/en/search?q=matrix&kind=movie");
  await waitForSearchSettled(page);

  const switchLink = page.getByRole("link", { name: "Switch language to Persian" });
  await expect(switchLink).toHaveAttribute(
    "href",
    "/fa/search?q=matrix&kind=movie",
  );
  await switchLink.click();

  await expect(page).toHaveURL(/\/fa\/search\?q=matrix&kind=movie$/);
  await expect(page.locator("html")).toHaveAttribute("lang", "fa");
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await expect(page.getByRole("heading", { level: 1 })).toContainText(
    "جست‌وجو و کشف",
  );
  await waitForSearchSettled(page);
  if (await page.getByTestId("search-empty").count()) {
    await expect(page.getByTestId("search-empty")).toContainText("عنوانی پیدا نشد");
  } else {
    await expect(page.getByTestId("title-card").first()).toBeVisible();
  }
});

test("search layout has no horizontal overflow at desktop and mobile widths", async ({
  page,
}) => {
  const viewports = [
    { width: 1280, height: 800 },
    { width: 390, height: 844 },
  ];
  const targets = [
    { path: "/fa/search", nav: "ناوبری اصلی" },
    { path: "/en/search?q=matrix", nav: "Primary navigation" },
  ];

  for (const viewport of viewports) {
    await page.setViewportSize(viewport);
    for (const target of targets) {
      await page.goto(target.path);
      await waitForSearchSettled(page);

      await expectNoHorizontalOverflow(page);
      await expect(page.getByRole("heading", { level: 1 })).toHaveCount(1);
      await expect(page.getByRole("banner")).toBeVisible();
      await expect(page.getByRole("main")).toBeVisible();
      await expect(page.getByRole("contentinfo")).toBeVisible();
      // Exactly one primary navigation is visible at this breakpoint.
      await expect(
        page.getByRole("navigation", { name: target.nav }),
      ).toHaveCount(1);
      await expect(page.getByRole("searchbox")).toBeVisible();
    }
  }
});
