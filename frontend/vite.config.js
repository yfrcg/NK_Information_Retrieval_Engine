import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { resolve } from "node:path";

export default defineConfig({
  plugins: [react()],
  build: {
    outDir: resolve(__dirname, "../app/static/react"),
    emptyOutDir: true,
    rollupOptions: {
      output: {
        entryFileNames: "assets/index.js",
        chunkFileNames: "assets/[name].js",
        assetFileNames: "assets/[name][extname]",
      },
    },
  },
  server: {
    proxy: {
      "/static": "http://127.0.0.1:8000",
      "/api": "http://127.0.0.1:8000",
      "/click": "http://127.0.0.1:8000",
      "/snapshot": "http://127.0.0.1:8000",
      "/login": "http://127.0.0.1:8000",
      "/register": "http://127.0.0.1:8000",
      "/logout": "http://127.0.0.1:8000",
      "/history": "http://127.0.0.1:8000",
      "/popular": "http://127.0.0.1:8000",
    },
  },
});
