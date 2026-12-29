import react from "@vitejs/plugin-react";
import { VitePWA } from "vite-plugin-pwa";
import { defineConfig } from "vitest/config";
import { API_PAGES } from "./src/app/apiRoutes";

// The dev server forwards /v1 and /auth to the API, so the browser sees one origin and needs no CORS.
// The end-to-end tests point it at their own API.
declare const process: { env: Record<string, string | undefined> }; // no @types/node for one line
const API_ORIGIN = process.env.API_ORIGIN ?? "http://127.0.0.1:8000";
export default defineConfig({
  plugins: [
    react(),
    // PWA: a manifest and a service worker so the app can be installed on a phone.
    VitePWA({
      registerType: "autoUpdate",
      workbox: { navigateFallbackDenylist: API_PAGES },
      manifest: {
        name: "AskIITJ",
        short_name: "AskIITJ",
        description: "Answers to IIT Jodhpur student questions, with sources.",
        theme_color: "#1d4ed8",
        background_color: "#ffffff",
        display: "standalone",
        icons: [{ src: "/icon.svg", sizes: "any", type: "image/svg+xml", purpose: "any" }],
      },
    }),
  ],
  server: { proxy: { "/v1": API_ORIGIN, "/auth": API_ORIGIN } },
  test: { environment: "node", include: ["src/**/*.test.ts"] },
});
