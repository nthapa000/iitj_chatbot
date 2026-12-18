import { useCallback, useReducer, useRef } from "react";
import { i18next, type Language } from "../i18n/i18n";
import { ChatApiError, streamChat } from "./chatClient";
import { chatReducer, initialChatState } from "./chatReducer";

// Plain-language text for a failed call; the server's own message when we have one.
function errorText(error: unknown): string {
  if (error instanceof ChatApiError) return error.message;
  return i18next.t("chat.errorGeneric");
}

// Connects the reducer to the API: send a question, stop it, retry the failed one.
export function useChat() {
  const [state, dispatch] = useReducer(chatReducer, initialChatState);
  const controller = useRef<AbortController | null>(null);

  // Send a question and feed every stream event into the reducer.
  const run = useCallback(async (text: string, conversationId: string | null) => {
    const abort = new AbortController();
    controller.current = abort;
    dispatch({ type: "sent", id: crypto.randomUUID(), text });
    try {
      const lang: Language = i18next.language === "hi" ? "hi" : "en"; // sent so the API knows the UI language
      const request = { message: text, conversationId: conversationId ?? undefined, lang };
      for await (const event of streamChat({ ...request, signal: abort.signal })) {
        dispatch({ type: "event", event });
      }
    } catch (error) {
      const stopped = error instanceof DOMException && error.name === "AbortError";
      dispatch(stopped ? { type: "stopped" } : { type: "failed", message: errorText(error) });
    }
  }, []);

  const send = (text: string) => run(text, state.conversationId);

  // Cancel the running stream; the partial answer stays on screen.
  const stop = () => controller.current?.abort();

  // Remove the failed turn and ask the same question again.
  const retry = () => {
    const lastQuestion = state.messages.at(-2);
    if (!lastQuestion) return;
    dispatch({ type: "discard_failed" });
    void run(lastQuestion.text, state.conversationId);
  };

  return { state, send, stop, retry };
}
