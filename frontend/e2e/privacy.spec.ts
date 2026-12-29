import { expect, test } from "@playwright/test";
import { fakeApi, PROFILE } from "./fakeApi";

test("the privacy notice is one click away for a guest", async ({ page }) => {
  await fakeApi(page);
  await page.goto("/");

  await page.getByRole("link", { name: "Privacy" }).click();

  await expect(page.getByRole("heading", { name: "Privacy" })).toBeVisible();
  await expect(page.getByText(/not run or endorsed by IIT Jodhpur/)).toBeVisible();
  await expect(page.getByText(/questions and answers 180 days/)).toBeVisible();
});

test("a student deletes their data only after saying yes", async ({ page }) => {
  const calls = await fakeApi(page, { me: PROFILE, others: { "DELETE /v1/me": null } });
  await page.goto("/profile");
  const remove = page.getByRole("button", { name: "Delete all my data" });

  page.once("dialog", (dialog) => void dialog.dismiss());
  await remove.click();
  expect(calls.filter((call) => call.path === "DELETE /v1/me")).toHaveLength(0);

  page.once("dialog", (dialog) => void dialog.accept());
  await remove.click();
  await page.waitForURL("/");
  expect(calls.filter((call) => call.path === "DELETE /v1/me")).toHaveLength(1);
});
