import { expect, test } from "@playwright/test";
import { ask } from "./fakeApi";

// The web app against the real API with fake models, on a migrated database (PR 6.3.5). Both
// questions are answered without a search, so what the database holds does not matter.
test("the real API answers a greeting and a personal question", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId("cohort")).toHaveText("Batch: not set");

  await ask(page, "hello");
  await expect(page.locator(".bubble-assistant")).not.toHaveText("");
  await ask(page, "What is my CGPA?");

  await expect(page.getByRole("link", { name: "Open the ERP portal" })).toBeVisible();
  await expect(page.getByRole("alert")).toHaveCount(0);
});
