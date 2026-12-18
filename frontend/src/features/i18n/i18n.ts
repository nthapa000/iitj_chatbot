import i18next from "i18next";
import { initReactI18next } from "react-i18next";
import { en } from "./locales/en";
import { hi } from "./locales/hi";

const STORAGE_KEY = "askiitj.lang";
export const LANGUAGES = ["en", "hi"] as const;
export type Language = (typeof LANGUAGES)[number];

// The language the student chose last time; English if none or unknown.
function savedLanguage(): Language {
  const saved = localStorage.getItem(STORAGE_KEY);
  return LANGUAGES.find((language) => language === saved) ?? "en";
}

// Start i18next with both languages; the choice is remembered in the browser.
void i18next.use(initReactI18next).init({
  resources: { en: { translation: en }, hi: { translation: hi } },
  lng: savedLanguage(),
  fallbackLng: "en",
  interpolation: { escapeValue: false }, // React already escapes text
});
i18next.on("languageChanged", (language) => localStorage.setItem(STORAGE_KEY, language));

export { i18next };
