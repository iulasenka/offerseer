import react from "@vitejs/plugin-react";
import type { Plugin } from "vite";
import { defineConfig } from "vitest/config";

/** Release builds only (dev tooling needs inline scripts): the UI may talk to the local core and nothing else. */
const CSP = [
  "default-src 'self'",
  "connect-src 'self' http://127.0.0.1:*",
  "style-src 'self' 'unsafe-inline'",
  "font-src 'self' data:",
  "img-src 'self' data:",
].join("; ");

function contentSecurityPolicy(): Plugin {
  return {
    name: "offerseer-csp",
    apply: "build",
    transformIndexHtml: () => [{ tag: "meta", attrs: { "http-equiv": "Content-Security-Policy", content: CSP }, injectTo: "head-prepend" }],
  };
}

// `wails dev` uses the Vite dev server on a fixed port; `wails build` embeds dist/ into the binary.
export default defineConfig({
  plugins: [react(), contentSecurityPolicy()],
  clearScreen: false,
  server: { port: 1420, strictPort: true, host: "127.0.0.1" },
  build: { target: "es2021", outDir: "dist", sourcemap: false },
  test: { environment: "jsdom", globals: true, setupFiles: ["src/test-setup.ts"] },
});
