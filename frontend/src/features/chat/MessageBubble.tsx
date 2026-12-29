import { useTranslation } from "react-i18next";
import { AnswerText } from "./AnswerText";
import type { Message } from "./chatReducer";
import { Feedback } from "./Feedback";
import { ReplyExtras, type Answered } from "./ReplyExtras";
import { Sources } from "./Sources";

interface Props {
  message: Message;
  signedIn: boolean;
  onRetry?: () => void; // only under the newest answer
  onChoose?: Answered; // only under the newest answer
}

// One message bubble, with the sources, notes and buttons of an answer.
export function MessageBubble({ message, signedIn, onRetry, onChoose }: Props) {
  const { t } = useTranslation();
  const answered = message.role === "assistant" && !message.streaming;
  return (
    <div className={`bubble bubble-${message.role}`}>
      {message.streaming && message.text === "" ? (
        <em>{t("chat.thinking")}</em>
      ) : (
        <AnswerText text={message.text} />
      )}
      {message.streaming && message.text !== "" && <span className="cursor">▍</span>}
      <Sources sources={message.citations ?? []} />
      <ReplyExtras message={message} onChoose={onChoose} />
      {answered && signedIn && message.answerId && <Feedback answerId={message.answerId} />}
      {message.error && (
        <p className="note note-error" role="alert">
          {message.error} {onRetry && <button onClick={onRetry}>{t("chat.retry")}</button>}
        </p>
      )}
    </div>
  );
}
