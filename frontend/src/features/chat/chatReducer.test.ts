import { describe, expect, it } from "vitest";
import { chatReducer, initialChatState, type ChatState } from "./chatReducer";
import type { FinalEvent } from "./events";

const cohort = { program: null, mode: null, joined: null };
const final: FinalEvent = {
  answer_id: "ans_1",
  status: "answered",
  verified: false,
  citations: [],
  cohort_used: cohort,
  clarify: null,
  office: null,
  erp_link: null,
};

// Apply several actions in order, starting from the empty state.
function run(...actions: Parameters<typeof chatReducer>[1][]): ChatState {
  return actions.reduce(chatReducer, initialChatState);
}

describe("chatReducer", () => {
  it("starts empty and idle", () => {
    expect(initialChatState).toEqual({ messages: [], conversationId: null, phase: "idle" });
  });

  it("sending adds the question and an empty streaming answer", () => {
    const state = run({ type: "sent", id: "1", text: "hi" });
    expect(state.phase).toBe("streaming");
    expect(state.messages).toMatchObject([
      { role: "user", text: "hi" },
      { role: "assistant", text: "", streaming: true },
    ]);
  });

  it("meta stores the conversation id and tokens append to the answer", () => {
    const state = run(
      { type: "sent", id: "1", text: "hi" },
      {
        type: "event",
        event: {
          type: "meta",
          data: { request_id: "r", conversation_id: "c_1", cohort_used: cohort },
        },
      },
      { type: "event", event: { type: "token", data: { text: "Hello " } } },
      { type: "event", event: { type: "token", data: { text: "there" } } },
    );
    expect(state.conversationId).toBe("c_1");
    expect(state.messages[1].text).toBe("Hello there");
  });

  it("final ends streaming, keeps the status and the verified flag", () => {
    const state = run(
      { type: "sent", id: "1", text: "hi" },
      { type: "event", event: { type: "final", data: final } },
    );
    expect(state.phase).toBe("idle");
    expect(state.messages[1]).toMatchObject({
      streaming: false,
      status: "answered",
      verified: false,
    });
  });

  it("a failure keeps the partial text and marks the answer as failed", () => {
    const state = run(
      { type: "sent", id: "1", text: "hi" },
      { type: "event", event: { type: "token", data: { text: "Part" } } },
      { type: "failed", message: "Try later" },
    );
    expect(state.phase).toBe("error");
    expect(state.messages[1]).toMatchObject({ text: "Part", streaming: false, error: "Try later" });
  });

  it("stopping keeps the partial text and goes back to idle", () => {
    const state = run(
      { type: "sent", id: "1", text: "hi" },
      { type: "event", event: { type: "token", data: { text: "Part" } } },
      { type: "stopped" },
    );
    expect(state.phase).toBe("idle");
    expect(state.messages[1]).toMatchObject({ text: "Part", streaming: false });
    expect(state.messages[1].error).toBeUndefined();
  });

  it("discarding a failed turn removes the question and the failed answer", () => {
    const state = run(
      { type: "sent", id: "1", text: "hi" },
      { type: "failed", message: "x" },
      { type: "discard_failed" },
    );
    expect(state.messages).toEqual([]);
    expect(state.phase).toBe("idle");
  });

  it("keeps earlier turns when a later turn fails and is discarded", () => {
    const state = run(
      { type: "sent", id: "1", text: "first" },
      { type: "event", event: { type: "final", data: final } },
      { type: "sent", id: "2", text: "second" },
      { type: "failed", message: "x" },
      { type: "discard_failed" },
    );
    expect(state.messages.map((message) => message.text)).toEqual(["first", ""]);
  });
});

describe("chatReducer with a sources event", () => {
  it("leaves the answer streaming and unchanged", () => {
    const before = run({ type: "sent", id: "1", text: "hi" });
    const sources = { type: "sources" as const, data: { items: [] } };
    const after = chatReducer(before, { type: "event", event: sources });
    expect(after).toEqual(before);
  });
});

describe("sources", () => {
  it("keeps the citations of the final event under the answer", () => {
    const cited = {
      n: 1,
      chunk_id: "c",
      title: "PG Regulations",
      page: 14,
      section: null,
      published: null,
      official_url: "https://iitj.ac.in/r.pdf",
    };
    const state = run(
      { type: "sent", id: "1", text: "hi" },
      { type: "event", event: { type: "final", data: { ...final, citations: [cited] } } },
    );
    expect(state.messages[1].citations).toEqual([cited]);
  });
});

describe("chatReducer with a batch and a reply's extras", () => {
  const asked = { type: "sent", id: "1", text: "MTech", question: "fee?" } as const;

  it("keeps what was tapped for the questions that follow", () => {
    const state = run(
      { ...asked, patch: { program: "MTech" } },
      { type: "event", event: { type: "final", data: final } },
      { type: "sent", id: "2", text: "July 2025", question: "fee?", patch: { joined: 202507 } },
    );
    expect(state.cohortPatch).toEqual({ program: "MTech", joined: 202507 });
    expect(state.messages.at(-1)?.question).toBe("fee?");
  });

  it("keeps the office, the clarify options and the answer id", () => {
    const office = { name: "Office of Students", email: null };
    const data = { ...final, status: "not_found" as const, office };
    const state = run(asked, { type: "event", event: { type: "final", data } });
    expect(state.messages[1]).toMatchObject({ office, answerId: "ans_1" });
  });

  it("forgets the batch of old answers when the profile changes", () => {
    const state = run(
      { ...asked, patch: { program: "MTech" } },
      { type: "event", event: { type: "final", data: final } },
      { type: "profile_changed" },
    );
    expect(state.cohortPatch).toBeUndefined();
    expect(state.cohortUsed).toBeUndefined();
    expect(state.messages).toHaveLength(2);
  });

  it("starts a new chat", () => {
    expect(run(asked, { type: "reset" })).toEqual(initialChatState);
  });
});
