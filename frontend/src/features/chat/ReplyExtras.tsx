import { useTranslation } from "react-i18next";
import type { Cohort } from "../account/cohort";
import type { Message } from "./chatReducer";
import type { Clarify, Office } from "./events";

export type Answered = (question: string, patch: Cohort, shown: string) => void;

type Checkable = Pick<Message, "status" | "verified" | "citations">;

// The tick, or the warning, about the numbers of an answer; old answers show it too.
export function Checked({ message }: { message: Checkable }) {
  const { t } = useTranslation();
  if (message.status === "could_not_verify")
    return <p className="note note-warning">{t("chat.couldNotVerify")}</p>;
  if (message.status !== "answered" || !message.citations?.length) return null;
  if (message.verified) return <p className="note note-checked">✓ {t("chat.verified")}</p>;
  return <p className="note">{t("chat.unverified")}</p>;
}

// Who to write to when the documents have no answer.
function OfficeCard({ office }: { office: Office }) {
  const { t } = useTranslation();
  return (
    <div className="card">
      <p>{t("chat.office", { name: office.name })}</p>
      {office.email && <a href={`mailto:${office.email}`}>{office.email}</a>}
    </div>
  );
}

// The answers to tap when the question depends on who is asking.
function Options({ clarify, onChoose }: { clarify: Clarify; onChoose: Answered }) {
  const question = clarify.question;
  return (
    <div className="options" role="group" aria-label={question}>
      {clarify.options.map((option) => (
        <button
          key={option.label}
          onClick={() => onChoose(question, option.cohort_patch, option.label)}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}

// What an answer carries besides its words. `onChoose` is given only where a tap still counts.
export function ReplyExtras({ message, onChoose }: { message: Message; onChoose?: Answered }) {
  const { t } = useTranslation();
  const { clarify, office, erpLink, question = "" } = message;
  return (
    <>
      <Checked message={message} />
      {clarify && onChoose && (
        <Options
          clarify={clarify}
          onChoose={(_, patch, label) => onChoose(question, patch, label)}
        />
      )}
      {office && <OfficeCard office={office} />}
      {erpLink && (
        <a className="card" href={erpLink} target="_blank" rel="noreferrer">
          {t("chat.erp")}
        </a>
      )}
    </>
  );
}
