import { API_URL, ApiError, errorFromResponse } from "../api/http";
import type { Cohort } from "../account/cohort";
import {
  errorEvent,
  finalEvent,
  sourcesEvent,
  type SourcesEvent,
  metaEvent,
  tokenEvent,
  type FinalEvent,
  type MetaEvent,
} from "./events";
import { createSseParser, type SseMessage } from "./sse";

export { ApiError as ChatApiError };

// What the UI sends: the question, an optional conversation, language and batch, an abort signal.
export interface ChatRequest {
  message: string;
  conversationId?: string;
  lang?: "en" | "hi" | "hi-Latn";
  cohort?: Cohort;
  signal?: AbortSignal;
}

// One validated event from the stream.
export type ChatEvent =
  | { type: "meta"; data: MetaEvent }
  | { type: "sources"; data: SourcesEvent }
  | { type: "token"; data: { text: string } }
  | { type: "final"; data: FinalEvent };

// Check one SSE message against the contract; null for an event name we do not know (ignored).
function toChatEvent(message: SseMessage): ChatEvent | null {
  const json: unknown = JSON.parse(message.data);
  if (message.event === "meta") return { type: "meta", data: metaEvent.parse(json) };
  if (message.event === "sources") return { type: "sources", data: sourcesEvent.parse(json) };
  if (message.event === "token") return { type: "token", data: tokenEvent.parse(json) };
  if (message.event === "final") return { type: "final", data: finalEvent.parse(json) };
  if (message.event !== "error") return null;
  const { code, message: text, request_id } = errorEvent.parse(json).error;
  throw new ApiError(code, text, request_id);
}

// Wrap any parse failure so the UI handles one error type.
function parseMessage(message: SseMessage): ChatEvent | null {
  try {
    return toChatEvent(message);
  } catch (error) {
    if (error instanceof ApiError) throw error;
    throw new ApiError("BAD_STREAM", "The answer stream was not understood.", null);
  }
}

// POST the question. A conversation the server no longer gives this session (signed out, or the
// session ran out) is dropped and the question is asked in a new one.
async function post(request: ChatRequest): Promise<Response> {
  const body = {
    message: request.message,
    conversation_id: request.conversationId,
    lang: request.lang,
    cohort: request.cohort,
  };
  const response = await fetch(`${API_URL}/v1/chat`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
    signal: request.signal,
  });
  if (response.status !== 404 || !request.conversationId) return response;
  return post({ ...request, conversationId: undefined });
}

// Yield the stream's events one by one; stops when `signal` aborts.
export async function* streamChat(request: ChatRequest): AsyncGenerator<ChatEvent> {
  const response = await post(request);
  if (!response.ok || !response.body) throw await errorFromResponse(response);

  const parser = createSseParser();
  const decoder = new TextDecoder();
  let sawFinal = false;
  for await (const chunk of response.body) {
    for (const message of parser.feed(decoder.decode(chunk, { stream: true }))) {
      const event = parseMessage(message);
      if (event === null) continue;
      if (event.type === "final") sawFinal = true;
      yield event;
    }
  }
  // A stream that closes without `final` or `error` is broken; fail so the chat does not hang.
  if (!sawFinal) throw new ApiError("BAD_STREAM", "The answer stream ended early.", null);
}
