import { defineConfig } from "@playwright/test";

const API_PORT = 8765; // not 8000, so that a developer's own API is never used
const WEB_PORT = 5175;
const DATABASE_URL = "postgresql+psycopg://askiitj:askiitj@127.0.0.1:5432/askiitj_test";

// Set here, so that no key in a local .env can reach a real model. Redis is left unreachable:
// the limits then count in the API process and a run leaves nothing behind.
const fakeProviders = {
  LLM_PROVIDER: "fake",
  LLM_FALLBACK_PROVIDER: "fake",
  EMBED_PROVIDER: "fake",
  RERANK_PROVIDER: "fake",
  EVAL_JUDGE_PROVIDER: "fake",
  REDIS_URL: "redis://127.0.0.1:1/0",
  GUEST_RATE_PER_MIN: "100", // a repeated run asks more than a guest may in a minute
  DATABASE_URL: process.env.E2E_DATABASE_URL ?? DATABASE_URL,
};

// Browser tests of the chat (PR 6.3): most fake the API in the browser, smoke.spec.ts runs it.
// They need `make up` and a migrated database (E2E_DATABASE_URL, else the test database).
export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  use: { baseURL: `http://127.0.0.1:${WEB_PORT}`, serviceWorkers: "block" },
  webServer: [
    {
      command: `uv run uvicorn app.main:app --port ${API_PORT} --loop asyncio:SelectorEventLoop`,
      cwd: "../backend",
      url: `http://127.0.0.1:${API_PORT}/healthz`,
      env: { ...(process.env as Record<string, string>), ...fakeProviders },
    },
    {
      command: `npm run dev -- --host 127.0.0.1 --port ${WEB_PORT} --strictPort`,
      url: `http://127.0.0.1:${WEB_PORT}`,
      env: {
        ...(process.env as Record<string, string>),
        API_ORIGIN: `http://127.0.0.1:${API_PORT}`,
      },
    },
  ],
});
