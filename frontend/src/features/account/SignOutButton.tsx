import { useMutation } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { signOut } from "./account";

// Sign out, and say so when it did not work: on a shared computer silence would mislead.
export function SignOutButton() {
  const { t } = useTranslation();
  const leave = useMutation({ mutationFn: signOut });
  return (
    <>
      <button type="button" onClick={() => leave.mutate()} disabled={leave.isPending}>
        {t("nav.signOut")}
      </button>
      {leave.isError && (
        <span className="note note-error" role="alert">
          {t("nav.signOutFailed")}
        </span>
      )}
    </>
  );
}
