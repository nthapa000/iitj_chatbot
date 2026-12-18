import { Route, Routes } from "react-router";
import { useTranslation } from "react-i18next";
import { ChatPage } from "../features/chat/ChatPage";
import { Layout } from "./Layout";

// Shown for any address the app does not know.
function NotFoundPage() {
  const { t } = useTranslation();
  return <p>{t("notFound.message")}</p>;
}

// Route table: every page lives inside the shared layout.
export function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<ChatPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
