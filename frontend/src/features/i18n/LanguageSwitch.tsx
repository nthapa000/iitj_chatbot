import { useTranslation } from "react-i18next";
import { LANGUAGES, type Language } from "./i18n";

// Each language is written in its own language so anyone can find it.
const LANGUAGE_NAMES: Record<Language, string> = { en: "English", hi: "हिन्दी" };

// Dropdown that switches the whole UI between English and Hindi.
export function LanguageSwitch() {
  const { t, i18n } = useTranslation();
  return (
    <select
      value={i18n.language}
      onChange={(event) => void i18n.changeLanguage(event.target.value)}
      aria-label={t("language.label")}
    >
      {LANGUAGES.map((language) => (
        <option key={language} value={language}>
          {LANGUAGE_NAMES[language]}
        </option>
      ))}
    </select>
  );
}
