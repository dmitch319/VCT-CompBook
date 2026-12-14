/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv, type UserConfig } from "vite";

// In development the API runs separately (uvicorn on :8000); /api is proxied to it so the
// browser sees one origin. In production set VITE_API_URL to the deployed API's URL.
export default defineConfig(({ mode }) => {
  // On Vercel there is no /api to fall back to: the build would ship a site whose every
  // request returns index.html. Fail the deploy instead.
  if (process.env.VERCEL && !loadEnv(mode, process.cwd(), "VITE_").VITE_API_URL) {
    throw new Error("Set VITE_API_URL in the Vercel project's environment variables");
  }
  return config;
});

const config = {
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: process.env.API_PROXY_TARGET ?? "http://localhost:8000",
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
  },
} satisfies UserConfig;
