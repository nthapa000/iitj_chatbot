import type { Page, Route } from "@playwright/test";

// Fakes of the API (DESIGN section 8), answered inside the browser. Invented data only.
export const PROFILE = {
  user_id: "u_1",
  role: "student",
  program: "MTech",
  mode: "regular",
  joined: 202507,
  consented: true,
  consent_notice: "What AskIITJ keeps about you.",
};
export const NO_COHORT = { program: null, mode: null, joined: null };

export const CITATION = {
  n: 1,
  chunk_id: "chunk-1",
  title: "PG Regulations",
  page: 14,
  section: "6.3 Attendance",
  published: "2023-02-20",
  official_url: "https://iitj.ac.in/regulations.pdf",
};

export const SOURCE = {
  chunk_id: "chunk-1",
  title: "PG Regulations",
  section: "6.3 Attendance",
  page: 14,
  bbox: null,
  published: "2023-02-20",
  official_url: "https://iitj.ac.in/regulations.pdf",
  text: "A student needs at least 75% attendance.",
  file_url: null,
};

// The final event of one answer; `over` changes what a test is about.
export function final(over: Record<string, unknown> = {}) {
  return {
    answer_id: "ans_1",
    status: "answered",
    verified: true,
    citations: [CITATION],
    cohort_used: NO_COHORT,
    clarify: null,
    office: null,
    erp_link: null,
    ...over,
  };
}

// One whole answer stream: meta, the text, the final event.
function stream(text: string, last: ReturnType<typeof final>): string {
  const events: [string, unknown][] = [
    ["meta", { request_id: "r1", conversation_id: "c_1", cohort_used: last.cohort_used }],
    ["token", { text }],
    ["final", last],
  ];
  return events.map(([name, data]) => `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`).join("");
}

export interface Call {
  path: string;
  body: Record<string, unknown> | null;
}

export interface Fakes {
  me?: typeof PROFILE | null; // null is a guest
  replies?: [string, ReturnType<typeof final>][]; // one per question, in order
  others?: Record<string, unknown>; // "METHOD /path" to a JSON answer, null for 204
}

const unauthenticated = {
  error: { code: "UNAUTHENTICATED", message: "Please sign in to continue.", request_id: "r" },
};

// Answer one request from the fakes.
async function answer(route: Route, key: string, fakes: Fakes) {
  if (key === "POST /v1/chat") {
    const [text, last] = fakes.replies?.shift() ?? ["No reply was prepared.", final()];
    return route.fulfill({ body: stream(text, last), contentType: "text/event-stream" });
  }
  if (key === "GET /v1/me" && !fakes.me)
    return route.fulfill({ status: 401, json: unauthenticated });
  const known: Record<string, unknown> = {
    "GET /v1/me": fakes.me,
    "GET /v1/suggestions": { questions: ["How is the CGPA calculated?"] },
    ...fakes.others,
  };
  if (!(key in known)) return route.fulfill({ status: 404, json: {} });
  if (known[key] === null) return route.fulfill({ status: 204 });
  return route.fulfill({ json: known[key] });
}

// Stand in for the API on this page and keep every call that was made.
export async function fakeApi(page: Page, fakes: Fakes = {}): Promise<Call[]> {
  const calls: Call[] = [];
  await page.route(
    (url) => url.pathname.startsWith("/v1/") || url.pathname.startsWith("/auth/"),
    async (route) => {
      const request = route.request();
      const path = new URL(request.url()).pathname;
      const key = `${request.method()} ${path}`;
      calls.push({ path: key, body: request.postDataJSON() });
      await answer(route, key, fakes);
    },
  );
  return calls;
}

// Type a question and send it.
export async function ask(page: Page, question: string) {
  await page.getByLabel("Your question").fill(question);
  await page.getByRole("button", { name: "Send" }).click();
}
