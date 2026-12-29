import { describe, expect, it } from "vitest";
import { API_PAGES } from "./apiRoutes";

// Whether the service worker would leave this navigation to the server.
const goesToTheServer = (path: string) => API_PAGES.some((pattern) => pattern.test(path));

describe("API_PAGES", () => {
  it.each(["/auth/google/login", "/auth/google/callback?code=x&state=y", "/v1/sources/abc"])(
    "lets %s reach the API instead of the cached app",
    (path) => expect(goesToTheServer(path)).toBe(true),
  );

  it.each(["/", "/chat", "/authors", "/settings?next=/auth/google/login"])(
    "keeps %s in the app",
    (path) => expect(goesToTheServer(path)).toBe(false),
  );
});
