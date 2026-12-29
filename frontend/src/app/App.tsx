import { Outlet, Route, Routes, useNavigate } from "react-router";
import { useTranslation } from "react-i18next";
import { signOut, useMe } from "../features/account/account";
import { ProfilePage } from "../features/account/ProfilePage";
import { ChatPage } from "../features/chat/ChatPage";
import { useChat } from "../features/chat/useChat";
import { ConversationPage, HistoryPage } from "../features/history/HistoryPage";
import { Layout } from "./Layout";

// Shown for any address the app does not know.
function NotFoundPage() {
  const { t } = useTranslation();
  return <p>{t("notFound.message")}</p>;
}

// Nothing of a signed-in student is kept before they have seen the notice and agreed: until then
// the profile screen stands where the chat would.
function NeedsConsent({ onSaved }: { onSaved: () => void }) {
  const { t } = useTranslation();
  const me = useMe();
  if (me.isPending) return <p>{t("app.loading")}</p>;
  if (me.isError && me.data === undefined)
    return (
      <div className="panel" role="alert">
        <p>{t("app.loadFailed")}</p>
        <button onClick={() => void me.refetch()}>{t("chat.retry")}</button>
        <button onClick={() => void signOut()}>{t("nav.signOut")}</button>
      </div>
    );
  if (me.data && !me.data.consented) return <ProfilePage onSaved={onSaved} />;
  return <Outlet />;
}

// Route table: every page lives inside the shared layout. The chat is kept here, so that it is
// still there after a look at the history.
export function App() {
  const chat = useChat();
  const navigate = useNavigate();
  const saved = () => {
    chat.forgetCohort();
    void navigate("/");
  };
  return (
    <Routes>
      <Route element={<Layout chat={chat} />}>
        <Route element={<NeedsConsent onSaved={saved} />}>
          <Route index element={<ChatPage chat={chat} />} />
          <Route path="history" element={<HistoryPage />} />
          <Route path="history/:id" element={<ConversationPage onDeleted={chat.dropped} />} />
        </Route>
        <Route path="profile" element={<ProfilePage onSaved={saved} />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
