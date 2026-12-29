import { useEffect, useRef, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { useMe } from "../account/account";
import { MessageBubble } from "./MessageBubble";
import { EmptyState } from "./Suggestions";
import type { Chat } from "./useChat";

const MAX_MESSAGE_CHARS = 1000; // same limit as the API

// The input line with send, or stop while an answer is coming.
function Composer({ chat }: { chat: Chat }) {
  const { t } = useTranslation();
  const [draft, setDraft] = useState("");
  const busy = chat.state.phase === "streaming";

  // Send the draft unless it is blank or an answer is still streaming.
  function submit(event: FormEvent) {
    event.preventDefault();
    const text = draft.trim();
    if (!text || busy) return;
    setDraft("");
    chat.send(text);
  }

  return (
    <form className="chat-form" onSubmit={submit}>
      <input
        value={draft}
        onChange={(event) => setDraft(event.target.value)}
        maxLength={MAX_MESSAGE_CHARS}
        placeholder={t("chat.placeholder")}
        aria-label={t("chat.inputLabel")}
      />
      {busy ? (
        <button type="button" onClick={chat.stop}>
          {t("chat.stop")}
        </button>
      ) : (
        <button type="submit" disabled={draft.trim() === ""}>
          {t("chat.send")}
        </button>
      )}
    </form>
  );
}

// The chat screen: the messages and the input line.
export function ChatPage({ chat }: { chat: Chat }) {
  const me = useMe();
  const bottom = useRef<HTMLDivElement>(null);
  const { messages } = chat.state;
  const newest = messages.at(-1);

  // Keep the newest text in view while it streams.
  useEffect(() => {
    bottom.current?.scrollIntoView?.({ block: "end" });
  }, [messages]);

  return (
    <div className="chat">
      <div className="chat-messages" aria-live="polite">
        {messages.length === 0 && <EmptyState onAsk={(question) => chat.send(question)} />}
        {messages.map((message) => (
          <MessageBubble
            key={message.id}
            message={message}
            signedIn={Boolean(me.data)}
            onRetry={message === newest ? chat.retry : undefined}
            onChoose={message === newest ? chat.send : undefined}
          />
        ))}
        <div ref={bottom} />
      </div>
      <Composer chat={chat} />
    </div>
  );
}
