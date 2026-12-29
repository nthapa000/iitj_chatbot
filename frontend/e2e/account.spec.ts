import { expect, test } from "@playwright/test";
import { fakeApi, PROFILE } from "./fakeApi";

test("a guest can ask, is offered sign-in and has no batch set", async ({ page }) => {
  await fakeApi(page);
  await page.goto("/");

  await expect(page.getByRole("link", { name: "Sign in" })).toHaveAttribute(
    "href",
    "/auth/google/login",
  );
  await expect(page.getByTestId("cohort")).toHaveText("Batch: not set");
  await expect(page.getByLabel("Your question")).toBeVisible();
});

test("a new student sees the notice and saves the profile before chatting", async ({ page }) => {
  const calls = await fakeApi(page, {
    me: {
      ...PROFILE,
      program: null as never,
      mode: null as never,
      joined: null as never,
      consented: false,
    },
    others: { "PUT /v1/me/profile": PROFILE },
  });
  await page.goto("/");

  await expect(page.getByText(PROFILE.consent_notice)).toBeVisible();
  await expect(page.getByLabel("Your question")).toHaveCount(0);

  await page.getByLabel("Programme").selectOption("MTech");
  await page.getByLabel("Mode").selectOption("regular");
  await page.getByLabel("Joining month").selectOption("7");
  await page.getByLabel("Joining year").selectOption("2025");
  await expect(page.getByRole("button", { name: "Save" })).toBeDisabled();
  await page.getByLabel("I have read this and agree").check();
  await page.getByRole("button", { name: "Save" }).click();

  await expect(page.getByLabel("Your question")).toBeVisible();
  await expect(page.getByTestId("cohort")).toHaveText("MTech · Regular · July 2025");
  const saved = calls.find((call) => call.path === "PUT /v1/me/profile");
  expect(saved?.body).toEqual({ program: "MTech", mode: "regular", joined: 202507, consent: true });
});

test("a signed-in student sees their batch and can sign out", async ({ page }) => {
  const calls = await fakeApi(page, { me: PROFILE, others: { "POST /auth/logout": null } });
  await page.goto("/");

  await expect(page.getByTestId("cohort")).toHaveText("MTech · Regular · July 2025");
  await page.getByRole("button", { name: "Sign out" }).click();

  await expect.poll(() => calls.some((call) => call.path === "POST /auth/logout")).toBe(true);
});
