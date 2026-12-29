import { Link, Outlet } from "react-router";
import { useTranslation } from "react-i18next";
import { SIGN_IN_URL, useMe } from "../features/account/account";
import { CohortChip } from "../features/account/CohortChip";
import { mergeCohort } from "../features/account/cohort";
import { SignOutButton } from "../features/account/SignOutButton";
import type { Chat } from "../features/chat/useChat";
import { LanguageSwitch } from "../features/i18n/LanguageSwitch";

// History, profile and sign-out for a student; sign-in for a guest.
function Nav({ onNewChat }: { onNewChat: () => void }) {
  const { t } = useTranslation();
  const me = useMe();
  return (
    <nav className="nav">
      <Link to="/" onClick={onNewChat}>
        {t("nav.newChat")}
      </Link>
      {me.data ? (
        <>
          <Link to="/history">{t("nav.history")}</Link>
          <Link to="/profile">{t("nav.profile")}</Link>
          <SignOutButton />
        </>
      ) : (
        // A full page load: the server, not the app, answers this address.
        <a href={SIGN_IN_URL}>{t("nav.signIn")}</a>
      )}
    </nav>
  );
}

// Page frame: header (name, links, batch, language), the current page, and the footer.
export function Layout({ chat }: { chat: Chat }) {
  const { t } = useTranslation();
  const me = useMe();
  const { cohortPatch, cohortUsed } = chat.state;
  return (
    <div className="layout">
      <header className="header">
        <Link to="/">AskIITJ</Link>
        <Nav onNewChat={chat.reset} />
        <CohortChip cohort={mergeCohort(me.data, cohortPatch, cohortUsed)} />
        <LanguageSwitch />
      </header>
      <main className="main">
        <Outlet />
      </main>
      <footer className="footer">
        {t("footer.unofficial")} · <Link to="/privacy">{t("footer.privacy")}</Link>
      </footer>
    </div>
  );
}
