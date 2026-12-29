import { expect, test } from "@playwright/test";
import { ask, fakeApi, final, PROFILE, SOURCE } from "./fakeApi";

const LIST = {
  items: [{ conversation_id: "c_1", title: "Hostel rules?", created_at: "2026-12-01T10:00:00Z" }],
  next_cursor: null,
};
const answer = {
  message_id: "ans_1",
  role: "assistant",
  text: "No pets are allowed [1].",
  status: "answered",
  verified: true,
  created_at: "2026-12-01T10:00:01Z",
  citations: [{ n: 1, chunk_id: "chunk-1", cited: true }],
};
const READ = {
  conversation_id: "c_1",
  messages: [
    { ...answer, message_id: "ans_1_q", role: "user", text: "Hostel rules?", citations: [] },
    answer,
  ],
};

test("a student reports a wrong answer", async ({ page }) => {
  const calls = await fakeApi(page, {
    me: PROFILE,
    replies: [["An answer [1].", final()]],
    others: { "POST /v1/feedback": null },
  });
  await page.goto("/");
  await ask(page, "What are the rules?");
  await page.getByRole("button", { name: "Report a problem" }).click();
  await page.getByLabel("What is wrong?").selectOption("outdated");
  await page.getByLabel("Details (optional)").fill("An older rule.");
  await page.getByRole("button", { name: "Send report" }).click();

  await expect(page.getByText("Thank you.")).toBeVisible();
  const sent = calls.find((call) => call.path === "POST /v1/feedback");
  expect(sent?.body).toEqual({
    answer_id: "ans_1",
    rating: -1,
    reason: "outdated",
    comment: "An older rule.",
  });
});

test("a student reads an old conversation and deletes it", async ({ page }) => {
  const calls = await fakeApi(page, {
    me: PROFILE,
    others: {
      "GET /v1/conversations": LIST,
      "GET /v1/conversations/c_1": READ,
      "GET /v1/sources/chunk-1": SOURCE,
      "DELETE /v1/conversations/c_1": null,
    },
  });
  await page.goto("/");
  await page.getByRole("link", { name: "History" }).click();
  await page.getByRole("link", { name: "Hostel rules?" }).click();

  await expect(page.getByText("No pets are allowed [1].")).toBeVisible();
  await expect(page.getByText("Numbers checked against the sources")).toBeVisible();
  await page.getByRole("button", { name: "Show passage" }).click();
  await expect(page.getByText(SOURCE.text)).toBeVisible();

  page.on("dialog", (dialog) => void dialog.accept());
  await page.getByRole("button", { name: "Delete" }).click();
  await expect.poll(() => calls.some((c) => c.path === "DELETE /v1/conversations/c_1")).toBe(true);
  await expect(page.getByRole("heading", { name: "Your conversations" })).toBeVisible();
});

test("a suggestion is asked with one tap, and the screen can be Hindi", async ({ page }) => {
  const calls = await fakeApi(page, { replies: [["It is a weighted average [1].", final()]] });
  await page.goto("/");
  await page.getByRole("button", { name: "How is the CGPA calculated?" }).click();
  await expect(page.getByText("It is a weighted average [1].")).toBeVisible();
  expect(calls.some((call) => call.path === "POST /v1/chat")).toBe(true);

  await page.getByRole("combobox", { name: "Language" }).selectOption("hi");
  await expect(page.getByRole("button", { name: "भेजें" })).toBeVisible();
});
