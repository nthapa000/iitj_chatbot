import { useTranslation } from "react-i18next";

// Whom to write to about one's data; named by the owner when the site is built.
const CONTACT: string = import.meta.env.VITE_GRIEVANCE_CONTACT ?? "";
const PARTS = ["unofficial", "kept", "use", "shared", "long", "rights"] as const;

// What is kept, for how long, and the student's choices (DESIGN section 17).
export function PrivacyPage() {
  const { t } = useTranslation();
  return (
    <article className="panel">
      <h2>{t("privacy.title")}</h2>
      {PARTS.map((part) => (
        <p key={part}>{t(`privacy.${part}`)}</p>
      ))}
      <p>{CONTACT ? t("privacy.contact", { contact: CONTACT }) : t("privacy.noContact")}</p>
    </article>
  );
}
