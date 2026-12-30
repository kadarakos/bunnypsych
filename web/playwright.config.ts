import { defineConfig } from "@playwright/test";

const PORT = 4179;

/** Tests the production build in the installed Chrome, with its real content security policy. */
export default defineConfig({
  testDir: "e2e",
  fullyParallel: true,
  use: { baseURL: `http://localhost:${PORT}`, channel: "chrome", locale: "en-GB", timezoneId: "Europe/Budapest" },
  webServer: {
    command: `vite build --outDir test-results/site && vite preview --outDir test-results/site --port ${PORT} --strictPort`,
    env: { VITE_GOOGLE_CLIENT_ID: "test-client.apps.googleusercontent.com" },
    port: PORT,
  },
});
