import { expect, test, type Page } from "@playwright/test";
import { ask, fakeApi, final, PROFILE } from "./fakeApi";

// What must not happen on a shared computer or when something fails (review of PR 6.3).
const SIGNED_OUT = {
  status: 401,
  json: { error: { code: "UNAUTHENTICATED", message: "Please sign in.", request_id: "r" } },
};
const BROKEN = {
  status: 503,
  json: { error: { code: "UPSTREAM_UNAVAILABLE", message: "Try later.", request_id: "r" } },
};
const LIST = {
  items: [{ conversation_id: "c_1", title: "Hostel rules?", created_at: "2026-12-01T10:00:00Z" }],
  next_cursor: null,
};
const said = {
  message_id: "ans_1",
  role: "assistant",
  text: "No pets are allowed.",
  status: "answered",
  verified: true,
  citations: [{ n: 1, chunk_id: "chunk-1", cited: false }],
};
const HISTORY = {
  "GET /v1/conversations": LIST,
  "GET /v1/conversations/c_1": { conversation_id: "c_1", messages: [said] },
  "DELETE /v1/conversations/c_1": null,
};

// A session that can be ended or a server that can break in the middle of a test.
async function switchableMe(page: Page) {
  const state = { answer: { status: 200, json: PROFILE as object } };
  await page.route("**/v1/me", (route) => route.fulfill(state.answer));
  return state;
}

async function openOldConversation(page: Page) {
  await page.getByRole("link", { name: "History" }).click();
  await page.getByRole("link", { name: "Hostel rules?" }).click();
  await expect(page.getByText("No pets are allowed.")).toBeVisible();
}

test("nothing can be asked before the account is known", async ({ page }) => {
  await fakeApi(page);
  let answer = () => {};
  const held = new Promise<void>((resolve) => (answer = resolve));
  await page.route("**/v1/me", async (route) => {
    await held;
    await route.fulfill({ json: PROFILE });
  });
  await page.goto("/");

  await expect(page.getByText("Loading…")).toBeVisible();
  await expect(page.getByLabel("Your question")).toHaveCount(0);
  answer();
  await expect(page.getByLabel("Your question")).toBeVisible();
});

test("a broken account check keeps the chat closed, on the profile page too", async ({ page }) => {
  await fakeApi(page);
  const me = await switchableMe(page);
  me.answer = BROKEN;
  await page.goto("/");

  await expect(page.getByText("Your account could not be loaded.")).toBeVisible();
  await expect(page.getByLabel("Your question")).toHaveCount(0);
  await page.goto("/profile");
  await expect(page.getByText("Your account could not be loaded.")).toBeVisible();
  await expect(page.getByText("Sign in to set your batch.")).toHaveCount(0);
  me.answer = { status: 200, json: PROFILE };
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByRole("button", { name: "Save" })).toBeVisible();
});

test("a student who has not agreed gets the notice on a deep link", async ({ page }) => {
  await fakeApi(page, { me: { ...PROFILE, consented: false }, others: HISTORY });
  await page.goto("/history/c_1");

  await expect(page.getByText(PROFILE.consent_notice)).toBeVisible();
  await expect(page.getByText("No pets are allowed.")).toHaveCount(0);
});

test("signing out leaves nothing of the student on the screen", async ({ page }) => {
  await fakeApi(page, {
    me: PROFILE,
    replies: [["A private answer.", final()]],
    others: { "POST /auth/logout": null },
  });
  const me = await switchableMe(page);
  await page.goto("/");
  await ask(page, "A private question");
  await expect(page.getByText("A private answer.")).toBeVisible();
  me.answer = SIGNED_OUT;
  await page.getByRole("button", { name: "Sign out" }).click();

  await expect(page.getByRole("link", { name: "Sign in" })).toBeVisible();
  await expect(page.getByText("A private question")).toHaveCount(0);
});

// The browser may bring back a whole earlier page from memory, as it was when it was left.
test("a page brought back from memory starts again", async ({ page }) => {
  await fakeApi(page, { replies: [["An answer.", final()]] });
  await page.goto("/");
  await ask(page, "An earlier question");
  await expect(page.getByText("An answer.")).toBeVisible();

  await page.evaluate(() => {
    setTimeout(() =>
      window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: true })),
    );
  });

  await expect(page.getByText("An earlier question")).toHaveCount(0);
});

test("a failed sign-out says the student is still signed in", async ({ page }) => {
  await fakeApi(page, { me: PROFILE });
  await page.route("**/auth/logout", (route) => route.abort());
  await page.goto("/");
  await page.getByRole("button", { name: "Sign out" }).click();

  await expect(page.getByRole("alert")).toContainText("You are still signed in");
});

test("an ended session shows as guest and hides old conversations", async ({ page }) => {
  await fakeApi(page, { me: PROFILE, others: HISTORY, replies: [["An answer.", final()]] });
  const me = await switchableMe(page);
  await page.goto("/");
  await openOldConversation(page);
  await page.getByRole("link", { name: "AskIITJ" }).click();
  me.answer = SIGNED_OUT;
  await ask(page, "A question");
  await expect(page.getByRole("link", { name: "Sign in" })).toBeVisible();
  await page.goBack();

  await expect(page.getByText("Sign in to see your conversations.")).toBeVisible();
  await expect(page.getByText("No pets are allowed.")).toHaveCount(0);
});

test("delete asks first, and clears the chat that was deleted", async ({ page }) => {
  const calls = await fakeApi(page, {
    me: PROFILE,
    others: HISTORY,
    replies: [["An answer.", final()]],
  });
  await page.goto("/");
  await ask(page, "A question to delete");
  await openOldConversation(page);
  await expect(page.getByRole("button", { name: "Show passage" })).toHaveCount(0); // not cited

  page.once("dialog", (dialog) => void dialog.dismiss());
  await page.getByRole("button", { name: "Delete" }).click();
  expect(calls.some((call) => call.path.startsWith("DELETE"))).toBe(false);
  page.once("dialog", (dialog) => void dialog.accept());
  await page.getByRole("button", { name: "Delete" }).click();
  await expect(page.getByRole("heading", { name: "Your conversations" })).toBeVisible();
  await page.getByRole("link", { name: "AskIITJ" }).click();

  await expect(page.getByLabel("Your question")).toBeVisible();
  await expect(page.getByText("A question to delete")).toHaveCount(0);
});

test("a tapped batch stays for later questions until the profile is saved", async ({ page }) => {
  const calls = await fakeApi(page, {
    me: PROFILE,
    others: { "PUT /v1/me/profile": PROFILE },
    replies: [
      [
        "Which?",
        final({
          status: "clarify",
          citations: [],
          clarify: {
            question: "Which?",
            options: [{ label: "PhD", cohort_patch: { program: "PhD" } }],
          },
        }),
      ],
      ["For PhD.", final()],
      ["Still PhD.", final()],
      ["From the profile.", final()],
    ],
  });
  await page.goto("/");
  await ask(page, "What is the fee?");
  await page.getByRole("button", { name: "PhD" }).click();
  await expect(page.getByText("For PhD.")).toBeVisible();
  await ask(page, "And the last date?");
  await expect(page.getByText("Still PhD.")).toBeVisible();
  await page.getByRole("link", { name: "Profile" }).click();
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByTestId("cohort")).toHaveText("MTech · Regular · July 2025");
  await ask(page, "And now?");
  await expect(page.getByText("From the profile.")).toBeVisible();

  const asked = calls.filter((call) => call.path === "POST /v1/chat");
  expect(asked[2].body).toMatchObject({ cohort: { program: "PhD" } });
  expect(asked[3].body).not.toHaveProperty("cohort");
});

test("only the newest failed question offers to try again", async ({ page }) => {
  await fakeApi(page, { replies: [["The second answer.", final()]] });
  let failing = true;
  await page.route("**/v1/chat", (route) => {
    if (!failing) return route.fallback();
    failing = false;
    return route.fulfill(BROKEN);
  });
  await page.goto("/");
  await ask(page, "First question");
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
  await ask(page, "Second question");
  await expect(page.getByText("The second answer.")).toBeVisible();

  await expect(page.getByRole("button", { name: "Try again" })).toHaveCount(0);
});

test("history failures are told in plain words and can be tried again", async ({ page }) => {
  await fakeApi(page, { me: PROFILE, others: { "GET /v1/conversations": { wrong: true } } });
  await page.goto("/history");

  await expect(page.getByRole("alert")).toContainText("Something went wrong");
  await expect(page.getByRole("alert")).not.toContainText("invalid_type");
  await page.route("**/v1/conversations", (route) => route.fulfill({ json: LIST }));
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByRole("link", { name: "Hostel rules?" })).toBeVisible();
});

test("a failed next page is told", async ({ page }) => {
  await fakeApi(page, {
    me: PROFILE,
    others: { "GET /v1/conversations": { ...LIST, next_cursor: "more" } },
  });
  await page.route("**/v1/conversations?cursor=more", (route) => route.fulfill(BROKEN));
  await page.goto("/history");
  await page.getByRole("button", { name: "Show more" }).click();

  await expect(page.getByRole("alert")).toContainText("Try later.");
});
