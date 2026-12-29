import { useMutation } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { deleteMyData } from "./account";

// Delete everything, after the student says yes; a failure is said aloud.
export function DeleteDataButton() {
  const { t } = useTranslation();
  const remove = useMutation({ mutationFn: deleteMyData });
  const ask = () => {
    if (window.confirm(t("profile.confirmDeleteData"))) remove.mutate();
  };
  return (
    <>
      <button type="button" onClick={ask} disabled={remove.isPending}>
        {t("profile.deleteData")}
      </button>
      {remove.isError && (
        <span className="note note-error" role="alert">
          {t("profile.deleteFailed")}
        </span>
      )}
    </>
  );
}
