import { useMutation } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { call } from "../api/http";

const REASONS = ["wrong", "outdated", "incomplete", "other"] as const;
const MAX_COMMENT_CHARS = 500; // same limit as the API

interface Thumb {
  rating: 1 | -1;
  reason?: string;
  comment?: string;
}

// The report behind a thumbs down: what is wrong, and details if the student wants.
function Report({ onSend }: { onSend: (thumb: Thumb) => void }) {
  const { t } = useTranslation();
  const [reason, setReason] = useState<string>("wrong");
  const [comment, setComment] = useState("");

  function submit(event: FormEvent) {
    event.preventDefault();
    onSend({ rating: -1, reason, comment: comment.trim() || undefined });
  }

  return (
    <form className="report" onSubmit={submit}>
      <label className="field">
        {t("feedback.reason")}
        <select value={reason} onChange={(event) => setReason(event.target.value)}>
          {REASONS.map((value) => (
            <option key={value} value={value}>
              {t(`feedback.${value}`)}
            </option>
          ))}
        </select>
      </label>
      <label className="field">
        {t("feedback.comment")}
        <textarea
          value={comment}
          maxLength={MAX_COMMENT_CHARS}
          onChange={(event) => setComment(event.target.value)}
        />
      </label>
      <button type="submit">{t("feedback.send")}</button>
    </form>
  );
}

// Thumbs under an answer, for signed-in students.
export function Feedback({ answerId }: { answerId: string }) {
  const { t } = useTranslation();
  const [reporting, setReporting] = useState(false);
  const send = useMutation({
    mutationFn: (thumb: Thumb) => call("POST", "/v1/feedback", { answer_id: answerId, ...thumb }),
  });
  if (send.isSuccess) return <p className="note">{t("feedback.thanks")}</p>;
  return (
    <div className="feedback">
      <button className="link" onClick={() => send.mutate({ rating: 1 })}>
        👍 {t("feedback.up")}
      </button>
      <button className="link" onClick={() => setReporting(!reporting)} aria-expanded={reporting}>
        👎 {t("feedback.down")}
      </button>
      {reporting && <Report onSend={send.mutate} />}
      {send.error && (
        <p className="note note-error" role="alert">
          {send.error.message}
        </p>
      )}
    </div>
  );
}
