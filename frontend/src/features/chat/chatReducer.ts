import type { ChatEvent } from "./chatClient";
import type { FinalEvent } from "./events";

// One bubble in the conversation: the student's question or the assistant's answer.
export interface Message {
  id: string;
  role: "user" | "assistant";
  text: string;
  streaming: boolean;
  status?: FinalEvent["status"];
  verified?: boolean;
  citations?: FinalEvent["citations"];
  error?: string;
}

// Everything the chat page needs to draw itself.
export interface ChatState {
  messages: Message[];
  conversationId: string | null;
  phase: "idle" | "streaming" | "error";
}

export type ChatAction =
  | { type: "sent"; id: string; text: string }
  | { type: "event"; event: ChatEvent }
  | { type: "failed"; message: string }
  | { type: "stopped" }
  | { type: "discard_failed" };

export const initialChatState: ChatState = { messages: [], conversationId: null, phase: "idle" };

// Change the last message (the answer being streamed) and leave the others as they are.
function updateLast(messages: Message[], change: (last: Message) => Message): Message[] {
  return messages.map((message, index) =>
    index === messages.length - 1 ? change(message) : message,
  );
}

// Apply one stream event to the answer being built.
function applyEvent(state: ChatState, event: ChatEvent): ChatState {
  if (event.type === "meta") return { ...state, conversationId: event.data.conversation_id };
  if (event.type === "sources") return state; // shown later, with the citations UI (PR 6.2)
  if (event.type === "token") {
    const messages = updateLast(state.messages, (last) => ({
      ...last,
      text: last.text + event.data.text,
    }));
    return { ...state, messages };
  }
  const messages = updateLast(state.messages, (last) => ({
    ...last,
    streaming: false,
    status: event.data.status,
    verified: event.data.verified,
    citations: event.data.citations,
  }));
  return { ...state, messages, phase: "idle" };
}

// Pure state machine of the chat: easy to test without a browser.
export function chatReducer(state: ChatState, action: ChatAction): ChatState {
  switch (action.type) {
    case "sent": {
      const question: Message = {
        id: action.id,
        role: "user",
        text: action.text,
        streaming: false,
      };
      const answer: Message = {
        id: `${action.id}-answer`,
        role: "assistant",
        text: "",
        streaming: true,
      };
      return { ...state, messages: [...state.messages, question, answer], phase: "streaming" };
    }
    case "event":
      return applyEvent(state, action.event);
    case "failed": {
      const messages = updateLast(state.messages, (last) => ({
        ...last,
        streaming: false,
        error: action.message,
      }));
      return { ...state, messages, phase: "error" };
    }
    case "stopped": {
      const messages = updateLast(state.messages, (last) => ({ ...last, streaming: false }));
      return { ...state, messages, phase: "idle" };
    }
    case "discard_failed":
      return { ...state, messages: state.messages.slice(0, -2), phase: "idle" };
  }
}
