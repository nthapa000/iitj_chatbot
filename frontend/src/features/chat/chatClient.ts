import {
  errorEvent,
  finalEvent,
  metaEvent,
  tokenEvent,
  type FinalEvent,
  type MetaEvent,
} from "./events";
import { createSseParser, type SseMessage } from "./sse";

// Base address of the API; empty in development because Vite proxies /v1 to it.
const API_URL: string = import.meta.env.VITE_API_URL ?? "";

// What the UI sends: the question, an optional conversation and language, an optional abort signal.
export interface ChatRequest {
  message: string;
  conversationId?: string;
  lang?: "en" | "hi" | "hi-Latn";
  signal?: AbortSignal;
}

// One validated event from the stream.
export type ChatEvent =
  | { type: "meta"; data: MetaEvent }
  | { type: "token"; data: { text: string } }
  | { type: "final"; data: FinalEvent };

// A failed chat call, from the error envelope or an error event, ready to show to the student.
export class ChatApiError extends Error {
  code: string;
  requestId: string | null;

  constructor(code: string, message: string, requestId: string | null) {
    super(message);
    this.name = "ChatApiError";
    this.code = code;
    this.requestId = requestId;
  }
}

// Read the standard error envelope of a failed response; fall back to a generic error.
async function errorFromResponse(response: Response): Promise<ChatApiError> {
  const parsed = errorEvent.safeParse(await response.json().catch(() => null));
  if (!parsed.success)
    return new ChatApiError("UNKNOWN", `Request failed (${response.status})`, null);
  const { code, message, request_id } = parsed.data.error;
  return new ChatApiError(code, message, request_id);
}

// Check one SSE message against the contract and turn it into a typed event.
function toChatEvent(message: SseMessage): ChatEvent {
  const json: unknown = JSON.parse(message.data);
  if (message.event === "meta") return { type: "meta", data: metaEvent.parse(json) };
  if (message.event === "token") return { type: "token", data: tokenEvent.parse(json) };
  if (message.event === "final") return { type: "final", data: finalEvent.parse(json) };
  const { code, message: text, request_id } = errorEvent.parse(json).error;
  throw new ChatApiError(code, text, request_id);
}

// Wrap any parse failure so the UI handles one error type.
function parseMessage(message: SseMessage): ChatEvent {
  try {
    return toChatEvent(message);
  } catch (error) {
    if (error instanceof ChatApiError) throw error;
    throw new ChatApiError("BAD_STREAM", "The answer stream was not understood.", null);
  }
}

// POST the question and yield the stream's events one by one; stops when `signal` aborts.
export async function* streamChat(request: ChatRequest): AsyncGenerator<ChatEvent> {
  const body = {
    message: request.message,
    conversation_id: request.conversationId,
    lang: request.lang,
  };
  const response = await fetch(`${API_URL}/v1/chat`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
    signal: request.signal,
  });
  if (!response.ok || !response.body) throw await errorFromResponse(response);

  const parser = createSseParser();
  const decoder = new TextDecoder();
  for await (const chunk of response.body) {
    for (const message of parser.feed(decoder.decode(chunk, { stream: true }))) {
      yield parseMessage(message);
    }
  }
}
