import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const API_PROXY = process.env.VITE_API_PROXY || "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  build: {
    sourcemap: false,
    outDir: "dist",
  },
  server: {
    host: process.env.HOST || "127.0.0.1",
    port: Number(process.env.PORT || 5173),
    strictPort: true,
    proxy: {
      "/api": { target: API_PROXY, changeOrigin: true },
      "/uploads": { target: API_PROXY, changeOrigin: true },
    },
  },
  preview: {
    host: process.env.HOST || "127.0.0.1",
    port: Number(process.env.PORT || 4173),
  },
});
