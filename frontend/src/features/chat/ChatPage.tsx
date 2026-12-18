import { useEffect, useRef, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import type { Message } from "./chatReducer";
import { useChat } from "./useChat";

const MAX_MESSAGE_CHARS = 1000; // same limit as the API

// Shown before the first question.
function EmptyState() {
  const { t } = useTranslation();
  return (
    <div className="chat-empty">
      <p>{t("chat.empty")}</p>
    </div>
  );
}

// One message bubble, with the loading, unverified and error notes under an answer.
function MessageBubble({ message, onRetry }: { message: Message; onRetry: () => void }) {
  const { t } = useTranslation();
  const isAnswer = message.role === "assistant";
  return (
    <div className={`bubble bubble-${message.role}`}>
      {message.streaming && message.text === "" ? <em>{t("chat.thinking")}</em> : message.text}
      {message.streaming && message.text !== "" && <span className="cursor">▍</span>}
      {isAnswer && message.status && !message.verified && (
        <p className="note">{t("chat.unverified")}</p>
      )}
      {message.error && (
        <p className="note note-error" role="alert">
          {message.error} <button onClick={onRetry}>{t("chat.retry")}</button>
        </p>
      )}
    </div>
  );
}

// The chat screen: message list, input box, send and stop buttons.
export function ChatPage() {
  const { t } = useTranslation();
  const { state, send, stop, retry } = useChat();
  const [draft, setDraft] = useState("");
  const bottom = useRef<HTMLDivElement>(null);
  const busy = state.phase === "streaming";

  // Keep the newest text in view while it streams.
  useEffect(() => {
    bottom.current?.scrollIntoView?.({ block: "end" });
  }, [state.messages]);

  // Send the draft unless it is blank or an answer is still streaming.
  function submit(event: FormEvent) {
    event.preventDefault();
    const text = draft.trim();
    if (!text || busy) return;
    setDraft("");
    void send(text);
  }

  return (
    <div className="chat">
      <div className="chat-messages" aria-live="polite">
        {state.messages.length === 0 && <EmptyState />}
        {state.messages.map((message) => (
          <MessageBubble key={message.id} message={message} onRetry={retry} />
        ))}
        <div ref={bottom} />
      </div>
      <form className="chat-form" onSubmit={submit}>
        <input
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          maxLength={MAX_MESSAGE_CHARS}
          placeholder={t("chat.placeholder")}
          aria-label={t("chat.inputLabel")}
        />
        {busy ? (
          <button type="button" onClick={stop}>
            {t("chat.stop")}
          </button>
        ) : (
          <button type="submit" disabled={draft.trim() === ""}>
            {t("chat.send")}
          </button>
        )}
      </form>
    </div>
  );
}
