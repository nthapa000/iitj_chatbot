import { expect, test } from "@playwright/test";
import { ask, fakeApi, final } from "./fakeApi";

const bare = { verified: false, citations: [] };

test("a clarify option asks the same question again with the batch", async ({ page }) => {
  const clarify = {
    question: "Which programme are you in?",
    options: [{ label: "MTech", cohort_patch: { program: "MTech" } }],
  };
  const used = { program: "MTech", mode: null, joined: null };
  const calls = await fakeApi(page, {
    replies: [
      [clarify.question, final({ ...bare, status: "clarify", clarify })],
      ["Here is the MTech rule [1].", final({ cohort_used: used })],
    ],
  });
  await page.goto("/");
  await ask(page, "What is the fee?");
  await page.getByRole("button", { name: "MTech" }).click();

  await expect(page.getByText("Here is the MTech rule [1].")).toBeVisible();
  await expect(page.getByTestId("cohort")).toHaveText("MTech");
  const asked = calls.filter((call) => call.path === "POST /v1/chat");
  expect(asked[1].body).toMatchObject({
    message: "What is the fee?",
    cohort: { program: "MTech" },
  });
  await expect(page.getByRole("button", { name: "MTech" })).toHaveCount(0);
});

test("an unanswered question names the office", async ({ page }) => {
  const office = { name: "Office of Students", email: "office_students@iitj.ac.in" };
  await fakeApi(page, {
    replies: [["I could not find this.", final({ ...bare, status: "not_found", office })]],
  });
  await page.goto("/");
  await ask(page, "Is there a pool?");

  await expect(page.getByRole("link", { name: office.email })).toHaveAttribute(
    "href",
    `mailto:${office.email}`,
  );
  await expect(page.getByText("Who can help: Office of Students")).toBeVisible();
});

test("a personal question links to the ERP portal", async ({ page }) => {
  const erp_link = "https://erp.iitj.ac.in";
  await fakeApi(page, {
    replies: [["That is in your account.", final({ ...bare, status: "personal", erp_link })]],
  });
  await page.goto("/");
  await ask(page, "What is my CGPA?");

  await expect(page.getByRole("link", { name: "Open the ERP portal" })).toHaveAttribute(
    "href",
    erp_link,
  );
});

test("an answer that failed the check is marked and keeps its sources", async ({ page }) => {
  const withheld = final({ status: "could_not_verify", verified: false });
  await fakeApi(page, { replies: [["Please read the sources.", withheld]] });
  await page.goto("/");
  await ask(page, "What is the fine?");

  await expect(page.getByText("Could not verify", { exact: false })).toBeVisible();
  await expect(page.getByRole("link", { name: "PG Regulations" })).toBeVisible();
});

test("the official list in a lookup answer can be opened", async ({ page }) => {
  const url = "https://iitj.ac.in/notices/shortlist.pdf#page=2";
  const reply = `This number is on these published lists.\n\n• Shortlist: page 2\n${url}`;
  await fakeApi(page, { replies: [[reply, final(bare)]] });
  await page.goto("/");
  await ask(page, "am I shortlisted? IITJ-RL-Ph.D.-CS-999");

  await expect(page.getByRole("link", { name: url })).toHaveAttribute("href", url);
});
