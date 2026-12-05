import react from "@vitejs/plugin-react";
import path from "node:path";
import { defineConfig } from "vitest/config";

// In development the API runs on :8000; in production FastAPI serves this build itself.
export default defineConfig({
  plugins: [react()],
  resolve: { alias: { "@": path.resolve(__dirname, "src") } },
  server: { port: 5173, proxy: { "/api": "http://localhost:8000", "/health": "http://localhost:8000" } },
  test: {
    environment: "jsdom", environmentOptions: { jsdom: { url: "http://localhost:8000/" } }, setupFiles: ["./src/test/setup.ts"],
    include: ["src/**/*.test.tsx"], testTimeout: 30000, hookTimeout: 60000, fileParallelism: false,
  },
  build: { outDir: "dist", sourcemap: false, chunkSizeWarningLimit: 900 },
});
