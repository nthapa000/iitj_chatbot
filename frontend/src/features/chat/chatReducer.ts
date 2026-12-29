import { mergeCohort, type Cohort } from "../account/cohort";
import type { ChatEvent } from "./chatClient";
import type { Clarify, FinalEvent, Office, ShownSource } from "./events";

// One bubble in the conversation: the student's question or the assistant's answer.
export interface Message {
  id: string;
  role: "user" | "assistant";
  text: string;
  streaming: boolean;
  question?: string; // what was sent for this answer, so that it can be asked again
  status?: FinalEvent["status"];
  verified?: boolean;
  citations?: ShownSource[];
  clarify?: Clarify | null;
  office?: Office | null;
  erpLink?: string | null;
  answerId?: string;
  error?: string;
}

// Everything the chat page needs to draw itself.
export interface ChatState {
  messages: Message[];
  conversationId: string | null;
  phase: "idle" | "streaming" | "error";
  cohortPatch?: Cohort; // what the student has tapped
  cohortUsed?: Cohort; // whose rules the last answer used
}

export type ChatAction =
  | { type: "sent"; id: string; text: string; question?: string; patch?: Cohort }
  | { type: "event"; event: ChatEvent }
  | { type: "failed"; message: string }
  | { type: "stopped" }
  | { type: "discard_failed" }
  | { type: "profile_changed" }
  | { type: "reset" };

export const initialChatState: ChatState = { messages: [], conversationId: null, phase: "idle" };

// Change the last message (the answer being streamed) and leave the others as they are.
function updateLast(messages: Message[], change: (last: Message) => Message): Message[] {
  return messages.map((message, index) =>
    index === messages.length - 1 ? change(message) : message,
  );
}

// Add the question and the empty answer that will be streamed into.
function addTurn(state: ChatState, action: ChatAction & { type: "sent" }): ChatState {
  const { id, text, question = text, patch } = action;
  const asked: Message = { id, role: "user", text, streaming: false };
  const answer: Message = {
    id: `${id}-answer`,
    role: "assistant",
    text: "",
    streaming: true,
    question,
  };
  const cohortPatch = patch ? mergeCohort(state.cohortPatch, patch) : state.cohortPatch;
  return {
    ...state,
    messages: [...state.messages, asked, answer],
    phase: "streaming",
    cohortPatch,
  };
}

// What the last event says about the answer.
function finished(last: Message, data: FinalEvent): Message {
  return {
    ...last,
    streaming: false,
    status: data.status,
    verified: data.verified,
    citations: data.citations,
    clarify: data.clarify,
    office: data.office,
    erpLink: data.erp_link,
    answerId: data.answer_id,
  };
}

// Apply one stream event to the answer being built.
function applyEvent(state: ChatState, event: ChatEvent): ChatState {
  const change = (next: (last: Message) => Message) => updateLast(state.messages, next);
  switch (event.type) {
    case "meta": {
      const { conversation_id: conversationId, cohort_used: cohortUsed } = event.data;
      return { ...state, conversationId, cohortUsed };
    }
    case "sources": {
      if (event.data.items.length === 0) return state;
      return { ...state, messages: change((last) => ({ ...last, citations: event.data.items })) };
    }
    case "token": {
      const text = event.data.text;
      return { ...state, messages: change((last) => ({ ...last, text: last.text + text })) };
    }
    case "final":
      return {
        ...state,
        messages: change((last) => finished(last, event.data)),
        phase: "idle",
      };
  }
}

// Pure state machine of the chat: easy to test without a browser.
export function chatReducer(state: ChatState, action: ChatAction): ChatState {
  switch (action.type) {
    case "sent":
      return addTurn(state, action);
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
    case "profile_changed":
      return { ...state, cohortPatch: undefined, cohortUsed: undefined };
    case "reset":
      return initialChatState;
  }
}
