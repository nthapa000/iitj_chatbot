import { useTranslation } from "react-i18next";
import { i18next } from "../i18n/i18n";
import { ApiError } from "./http";

// Plain words for a failed call: the server's own when we have them, never a program's.
export function errorText(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  return i18next.t("chat.errorGeneric");
}

// A failure the student can read, with a second try where one makes sense.
export function Failure({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const { t } = useTranslation();
  return (
    <p className="note note-error" role="alert">
      {errorText(error)} {onRetry && <button onClick={onRetry}>{t("chat.retry")}</button>}
    </p>
  );
}
