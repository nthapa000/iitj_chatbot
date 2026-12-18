import { Route, Routes } from "react-router";
import { Layout } from "./Layout";

// Placeholder chat page; the real one arrives in sub-task 1.3.3.
function ChatPage() {
  return <p>Chat will appear here.</p>;
}

// Shown for any address the app does not know.
function NotFoundPage() {
  return <p>Page not found.</p>;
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
