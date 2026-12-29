import { expect, test } from "@playwright/test";
import { ask, CITATION, fakeApi, final, SOURCE } from "./fakeApi";

test("a checked answer has a tick, its sources and the cited passage", async ({ page }) => {
  await fakeApi(page, {
    replies: [["You need at least 75% attendance [1].", final()]],
    others: { "GET /v1/sources/chunk-1": SOURCE },
  });
  await page.goto("/");
  await ask(page, "What attendance do I need?");

  await expect(page.getByText("You need at least 75% attendance [1].")).toBeVisible();
  await expect(page.getByText("Numbers checked against the sources")).toBeVisible();
  await expect(page.getByRole("link", { name: CITATION.title })).toHaveAttribute(
    "href",
    `${CITATION.official_url}#page=14`,
  );
  await page.getByRole("button", { name: "Show passage" }).click();
  await expect(page.getByText(SOURCE.text)).toBeVisible();
  await expect(page.getByRole("link", { name: "Open the official page" })).toHaveAttribute(
    "href",
    `${SOURCE.official_url}#page=14`,
  );
});

test("an unchecked answer says so instead of showing the tick", async ({ page }) => {
  await fakeApi(page, { replies: [["The hostel has a warden [1].", final({ verified: false })]] });
  await page.goto("/");
  await ask(page, "Who runs the hostel?");

  await expect(page.getByText("Numbers are not checked yet")).toBeVisible();
  await expect(page.getByText("Numbers checked against the sources")).toHaveCount(0);
});

test("a cited web page opens at the words of the passage", async ({ page }) => {
  const official_url = "https://iitj.ac.in/office-of-students/en/hostel";
  await fakeApi(page, {
    replies: [["Laundry is done twice a week [1].", final()]],
    others: {
      "GET /v1/sources/chunk-1": { ...SOURCE, official_url, text: "Laundry is done twice a week" },
    },
  });
  await page.goto("/");
  await ask(page, "When is laundry done?");
  await page.getByRole("button", { name: "Show passage" }).click();

  await expect(page.getByRole("link", { name: "Open the official page" })).toHaveAttribute(
    "href",
    `${official_url}#:~:text=Laundry%20is%20done%20twice%20a%20week`,
  );
});
