import type { Page } from "@playwright/test";

const SETTLE_TIMEOUT_MS = 20_000;

// The development catalog may be empty or populated (with TMDB_API_KEY and a
// completed sync). These helpers wait until a data view has rendered either an
// honest empty state or real result cards, so specs do not depend on catalog
// contents while still asserting the right state for whichever one it is.
async function waitForAnyTestId(page: Page, testIds: string[]) {
  const selector = testIds.map((id) => `[data-testid="${id}"]`).join(", ");
  await page.locator(selector).first().waitFor({
    state: "visible",
    timeout: SETTLE_TIMEOUT_MS,
  });
}

export async function waitForCatalogSettled(page: Page) {
  await waitForAnyTestId(page, ["catalog-empty", "title-card"]);
}

export async function waitForSearchSettled(page: Page) {
  await waitForAnyTestId(page, ["search-empty", "title-card"]);
}

export async function waitForPeopleSettled(page: Page) {
  await waitForAnyTestId(page, ["people-empty", "person-card"]);
}
