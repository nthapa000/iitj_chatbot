import { Outlet } from "react-router";
import { useTranslation } from "react-i18next";
import { LanguageSwitch } from "../features/i18n/LanguageSwitch";

// Page frame: header (name, cohort chip, language), the current page, and the footer.
export function Layout() {
  const { t } = useTranslation();
  return (
    <div className="layout">
      <header className="header">
        <span>AskIITJ</span>
        {/* Placeholder: the real cohort arrives with identity (PR 6.1). */}
        <span className="chip">{t("cohort.notSet")}</span>
        <LanguageSwitch />
      </header>
      <main className="main">
        <Outlet />
      </main>
      <footer className="footer">{t("footer.unofficial")}</footer>
    </div>
  );
}
