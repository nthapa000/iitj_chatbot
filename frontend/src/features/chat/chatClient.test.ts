import { afterEach, describe, expect, it, vi } from "vitest";
import { ChatApiError, streamChat, type ChatEvent } from "./chatClient";
import stubStream from "./fixtures/stub-stream.sse?raw";

// Build a streaming Response whose body arrives in the given text pieces.
function streamResponse(pieces: string[], status = 200): Response {
  const encoder = new TextEncoder();
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      pieces.forEach((piece) => controller.enqueue(encoder.encode(piece)));
      controller.close();
    },
  });
  return new Response(body, { status, headers: { "content-type": "text/event-stream" } });
}

// Collect every event a stream call produces.
async function collect(stream: AsyncIterable<ChatEvent>) {
  const events: ChatEvent[] = [];
  for await (const event of stream) events.push(event);
  return events;
}

afterEach(() => vi.unstubAllGlobals());

describe("streamChat", () => {
  it("yields typed meta, token and final events from a recorded stream", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(streamResponse([stubStream])));
    const events = await collect(streamChat({ message: "hello" }));
    expect(events[0].type).toBe("meta");
    expect(events.at(-1)?.type).toBe("final");
    const final = events.at(-1);
    if (final?.type === "final") {
      expect(final.data.status).toBe("answered");
      expect(final.data.verified).toBe(false);
    }
  });

  it("posts the message as json to /v1/chat", async () => {
    const fetchMock = vi.fn().mockResolvedValue(streamResponse([stubStream]));
    vi.stubGlobal("fetch", fetchMock);
    await collect(streamChat({ message: "hello", lang: "hi" }));
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/v1/chat");
    expect(JSON.parse(init.body)).toEqual({ message: "hello", lang: "hi" });
  });

  it("throws the server error envelope when the request fails before streaming", async () => {
    const envelope = {
      error: { code: "UPSTREAM_UNAVAILABLE", message: "Try later", request_id: "r1" },
    };
    const response = new Response(JSON.stringify(envelope), { status: 503 });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response));
    const failure = collect(streamChat({ message: "hello" }));
    await expect(failure).rejects.toMatchObject({ code: "UPSTREAM_UNAVAILABLE", requestId: "r1" });
    await expect(failure).rejects.toBeInstanceOf(ChatApiError);
  });

  it("turns an error event in the stream into a thrown error", async () => {
    const text =
      'event: error\ndata: {"error":{"code":"UPSTREAM_UNAVAILABLE","message":"Broke","request_id":"r2"}}\n\n';
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(streamResponse([text])));
    await expect(collect(streamChat({ message: "hello" }))).rejects.toMatchObject({
      code: "UPSTREAM_UNAVAILABLE",
      requestId: "r2",
    });
  });

  it("rejects an event whose data does not match the contract", async () => {
    const text = 'event: token\ndata: {"wrong":1}\n\n';
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(streamResponse([text])));
    await expect(collect(streamChat({ message: "hello" }))).rejects.toBeInstanceOf(ChatApiError);
  });

  it("stops when the caller aborts", async () => {
    const controller = new AbortController();
    vi.stubGlobal(
      "fetch",
      vi.fn((_url: string, init: RequestInit) => {
        return new Promise((_resolve, reject) => {
          init.signal?.addEventListener("abort", () => reject(new DOMException("x", "AbortError")));
        });
      }),
    );
    const running = collect(streamChat({ message: "hello", signal: controller.signal }));
    controller.abort();
    await expect(running).rejects.toMatchObject({ name: "AbortError" });
  });
});

describe("streamChat with other streams", () => {
  it("yields a sources event sent before the tokens", async () => {
    const sources =
      'event: sources\ndata: {"items":[{"n":1,"chunk_id":"c1","title":"Rules","page":14,"published":"2023-02-20"}]}\n\n';
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(streamResponse([sources, stubStream])));
    const events = await collect(streamChat({ message: "hello" }));
    expect(events[0]).toMatchObject({ type: "sources", data: { items: [{ n: 1, page: 14 }] } });
    expect(events.at(-1)?.type).toBe("final");
  });

  it("ignores an event name it does not know", async () => {
    const unknown = 'event: future_thing\ndata: {"x":1}\n\n';
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(streamResponse([unknown, stubStream])));
    const events = await collect(streamChat({ message: "hello" }));
    expect(events.at(-1)?.type).toBe("final");
  });

  it("throws when the stream ends without a final event", async () => {
    const tokensOnly = 'event: token\ndata: {"text":"Part"}\n\n';
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(streamResponse([tokensOnly])));
    await expect(collect(streamChat({ message: "hello" }))).rejects.toMatchObject({
      code: "BAD_STREAM",
    });
  });
});

describe("streamChat when the conversation is gone", () => {
  // What the API says for a conversation this session may not continue (signed out, expired).
  const gone = () =>
    new Response(
      JSON.stringify({ error: { code: "NOT_FOUND", message: "No such one", request_id: "r3" } }),
      { status: 404 },
    );

  it("asks again in a new conversation", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(gone())
      .mockResolvedValueOnce(streamResponse([stubStream]));
    vi.stubGlobal("fetch", fetchMock);
    const events = await collect(streamChat({ message: "hello", conversationId: "c_old" }));
    expect(events.at(-1)?.type).toBe("final");
    expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toEqual({ message: "hello" });
  });

  it("gives the error when there was no conversation to drop", async () => {
    const fetchMock = vi.fn().mockImplementation(async () => gone());
    vi.stubGlobal("fetch", fetchMock);
    await expect(collect(streamChat({ message: "hello" }))).rejects.toMatchObject({
      code: "NOT_FOUND",
    });
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});

describe("streamChat with a batch", () => {
  it("sends the tapped batch with the question", async () => {
    const fetchMock = vi.fn().mockResolvedValue(streamResponse([stubStream]));
    vi.stubGlobal("fetch", fetchMock);
    await collect(streamChat({ message: "fee?", cohort: { program: "MTech" } }));
    const body = JSON.parse(fetchMock.mock.calls[0][1].body);
    expect(body).toEqual({ message: "fee?", cohort: { program: "MTech" } });
  });
});
