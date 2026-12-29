import { useTranslation } from "react-i18next";
import { SignOutButton } from "./SignOutButton";

// Shown when it cannot be told who is signed in: nothing is asked until that is known.
export function AccountFailed({ onRetry }: { onRetry: () => void }) {
  const { t } = useTranslation();
  return (
    <div className="panel">
      <p role="alert">{t("app.loadFailed")}</p>
      <button onClick={onRetry}>{t("chat.retry")}</button>
      <SignOutButton />
    </div>
  );
}
