import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useReducer, useRef } from "react";
import { ME } from "../account/account";
import { mergeCohort, type Cohort } from "../account/cohort";
import { i18next, type Language } from "../i18n/i18n";
import { ChatApiError, streamChat, type ChatRequest } from "./chatClient";
import { chatReducer, initialChatState } from "./chatReducer";

// Plain-language text for a failed call; the server's own message when we have one.
function errorText(error: unknown): string {
  if (error instanceof ChatApiError) return error.message;
  return i18next.t("chat.errorGeneric");
}

// The request for one question; an empty batch is not sent.
function requestFor(question: string, conversationId: string | null, cohort: Cohort) {
  const lang: Language = i18next.language === "hi" ? "hi" : "en"; // the UI language
  const request: ChatRequest = { message: question, lang };
  if (conversationId) request.conversationId = conversationId;
  if (Object.keys(cohort).length > 0) request.cohort = cohort;
  return request;
}

// Connects the reducer to the API: send a question, stop it, retry the failed one.
export function useChat() {
  const [state, dispatch] = useReducer(chatReducer, initialChatState);
  const controller = useRef<AbortController | null>(null);
  const queries = useQueryClient();

  // Feed every stream event of one question into the reducer.
  const run = useCallback(
    async (request: ChatRequest) => {
      const abort = new AbortController();
      controller.current = abort;
      try {
        for await (const event of streamChat({ ...request, signal: abort.signal })) {
          dispatch({ type: "event", event });
        }
      } catch (error) {
        const stopped = error instanceof DOMException && error.name === "AbortError";
        dispatch(stopped ? { type: "stopped" } : { type: "failed", message: errorText(error) });
      }
      // A session can end at any time: look again who is signed in.
      void queries.invalidateQueries({ queryKey: ME });
    },
    [queries],
  );

  // `shown` is what the student sees as theirs when it differs from what is sent.
  function send(question: string, patch?: Cohort, shown = question) {
    dispatch({ type: "sent", id: crypto.randomUUID(), text: shown, question, patch });
    const cohort = mergeCohort(state.cohortPatch, patch);
    void run(requestFor(question, state.conversationId, cohort));
  }

  // Cancel the running stream; the partial answer stays on screen.
  const stop = () => controller.current?.abort();

  // Remove the failed turn and ask the same question again.
  function retry() {
    const [asked, failed] = state.messages.slice(-2);
    if (!failed?.question) return;
    dispatch({ type: "discard_failed" });
    const { question } = failed;
    dispatch({ type: "sent", id: crypto.randomUUID(), text: asked.text, question });
    void run(requestFor(question, state.conversationId, state.cohortPatch ?? {}));
  }

  // Leave this conversation and start an empty one.
  function reset() {
    stop();
    dispatch({ type: "reset" });
  }

  // A deleted conversation must not stay on the screen.
  const dropped = (conversationId: string) => {
    if (conversationId === state.conversationId) reset();
  };

  const forgetCohort = () => dispatch({ type: "profile_changed" });

  return { state, send, stop, retry, reset, dropped, forgetCohort };
}

export type Chat = ReturnType<typeof useChat>;
