import { afterEach, describe, expect, it, vi } from "vitest";
import { fetchMe } from "./account";
import { mergeCohort, joinedParts } from "./cohort";

const profile = {
  user_id: "u_1",
  role: "student",
  program: "MTech",
  mode: "regular",
  joined: 202507,
  consented: true,
  consent_notice: "notice",
};

afterEach(() => vi.unstubAllGlobals());

describe("fetchMe", () => {
  it("is null for a guest", async () => {
    const body = { error: { code: "UNAUTHENTICATED", message: "Sign in", request_id: "r" } };
    const refused = new Response(JSON.stringify(body), { status: 401 });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(refused));
    await expect(fetchMe()).resolves.toBeNull();
  });

  it("gives the profile of a signed-in student", async () => {
    const found = new Response(JSON.stringify(profile));
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(found));
    await expect(fetchMe()).resolves.toEqual(profile);
  });

  it("does not take a broken server for a guest", async () => {
    const broken = new Response("oops", { status: 500 });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(broken));
    await expect(fetchMe()).rejects.toMatchObject({ status: 500 });
  });
});

describe("mergeCohort", () => {
  it("lets a later value win and ignores what is not known", () => {
    const profileCohort = { program: "BTech", mode: "regular", joined: 202407 };
    const used = { program: "MTech", mode: null, joined: null };
    expect(mergeCohort(profileCohort, undefined, used)).toEqual({
      program: "MTech",
      mode: "regular",
      joined: 202407,
    });
  });

  it("splits a joining month", () => {
    expect(joinedParts(202501)).toEqual({ year: 2025, month: 1 });
  });
});
