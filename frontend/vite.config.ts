import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

// Backend FastAPI chạy ở cổng 8000 (run_server.bat). Đổi bằng biến môi trường VITE_API_TARGET nếu cần.
const target = process.env.VITE_API_TARGET ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": { target, changeOrigin: true },
      "/health": { target, changeOrigin: true },
    },
  },
  preview: {
    port: 4173,
    proxy: {
      "/api": { target, changeOrigin: true },
      "/health": { target, changeOrigin: true },
    },
  },
  test: { environment: "node" },
});
