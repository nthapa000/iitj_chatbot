import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router";
import { App } from "./App";
import "../features/i18n/i18n";
import "./app.css";

// A browser may bring back a whole page from memory, as it was when it was left: start again.
window.addEventListener("pageshow", (event) => {
  if (event.persisted) window.location.reload();
});

// Server data is read again after a minute, so an ended session is noticed.
const queries = new QueryClient({ defaultOptions: { queries: { staleTime: 60_000 } } });

// Mount the app into the page.
createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queries}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
