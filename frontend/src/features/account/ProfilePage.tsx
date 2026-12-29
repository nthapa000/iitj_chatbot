import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Failure } from "../api/Failure";
import { useMe, useSaveProfile, type Profile } from "./account";
import { AccountFailed } from "./AccountFailed";
import { FIRST_JOINING_YEAR, joinedParts, MODES, monthName, PROGRAMS } from "./cohort";
import { DeleteDataButton } from "./DeleteDataButton";
import { SignOutButton } from "./SignOutButton";

interface Choice {
  value: string;
  label: string;
}

// One labelled drop-down of the form.
function Select(props: {
  label: string;
  value: string;
  choices: Choice[];
  onChange: (value: string) => void;
}) {
  const { t } = useTranslation();
  return (
    <label className="field">
      {props.label}
      <select value={props.value} onChange={(event) => props.onChange(event.target.value)}>
        <option value="">{t("profile.choose")}</option>
        {props.choices.map((choice) => (
          <option key={choice.value} value={choice.value}>
            {choice.label}
          </option>
        ))}
      </select>
    </label>
  );
}

// What the form starts with: the saved profile, or nothing chosen.
function startValues(profile: Profile) {
  const joined = profile.joined ? joinedParts(profile.joined) : null;
  return {
    program: profile.program ?? "",
    mode: profile.mode ?? "",
    month: joined ? String(joined.month) : "",
    year: joined ? String(joined.year) : "",
    agreed: profile.consented,
  };
}

// The choices of the four drop-downs.
function useChoices() {
  const { t, i18n } = useTranslation();
  const thisYear = new Date().getFullYear();
  return {
    program: PROGRAMS.map((value) => ({ value, label: value })),
    mode: MODES.map((value) => ({ value, label: t(`mode.${value}`) })),
    month: Array.from({ length: 12 }, (_, index) => ({
      value: String(index + 1),
      label: monthName(index + 1, i18n.language),
    })),
    year: Array.from({ length: thisYear - FIRST_JOINING_YEAR + 1 }, (_, index) => ({
      value: String(thisYear - index),
      label: String(thisYear - index),
    })),
  };
}

// The notice, the four choices and the consent box.
function ProfileForm({ profile, onSaved }: { profile: Profile; onSaved: () => void }) {
  const { t } = useTranslation();
  const [values, setValues] = useState(() => startValues(profile));
  const choices = useChoices();
  const save = useSaveProfile();
  const { program, mode, month, year, agreed } = values;
  const complete = program && mode && month && year && agreed;
  const set = (name: string) => (value: string | boolean) =>
    setValues((old) => ({ ...old, [name]: value }));

  function submit(event: FormEvent) {
    event.preventDefault();
    const joined = Number(year) * 100 + Number(month);
    save.mutate({ program, mode, joined, consent: true }, { onSuccess: onSaved });
  }

  return (
    <form className="panel" onSubmit={submit}>
      <h2>{t("profile.title")}</h2>
      <p>
        <strong>{t("profile.noticeLead")}</strong> {profile.consent_notice}
      </p>
      <Select
        label={t("profile.program")}
        value={program}
        choices={choices.program}
        onChange={set("program")}
      />
      <Select
        label={t("profile.mode")}
        value={mode}
        choices={choices.mode}
        onChange={set("mode")}
      />
      <Select
        label={t("profile.joinedMonth")}
        value={month}
        choices={choices.month}
        onChange={set("month")}
      />
      <Select
        label={t("profile.joinedYear")}
        value={year}
        choices={choices.year}
        onChange={set("year")}
      />
      <label>
        <input type="checkbox" checked={agreed} onChange={(e) => set("agreed")(e.target.checked)} />{" "}
        {t("profile.agree")}
      </label>
      {save.error && <Failure error={save.error} />}
      <button type="submit" disabled={!complete || save.isPending}>
        {t("profile.save")}
      </button>
      <SignOutButton />
      <DeleteDataButton />
    </form>
  );
}

// The profile of the signed-in student; a guest has none.
export function ProfilePage({ onSaved }: { onSaved: () => void }) {
  const { t } = useTranslation();
  const me = useMe();
  if (me.isPending) return <p>{t("app.loading")}</p>;
  if (me.isError && me.data === undefined)
    return <AccountFailed onRetry={() => void me.refetch()} />;
  if (!me.data) return <p>{t("profile.signInFirst")}</p>;
  return <ProfileForm profile={me.data} onSaved={onSaved} />;
}
