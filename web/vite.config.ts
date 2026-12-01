import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "");

  // Backend origin only (no path). nginx exposes the API under <base>/api and
  // strips the prefix before forwarding to FastAPI.
  const BACKEND = env.VITE_BACKEND_URL || "http://127.0.0.1:8000";

  // Public sub-path the dashboard is served from. Keep this in sync with the
  // `location /trading/` block in nginx.
  const BASE = env.VITE_BASE_PATH || "/trading/";
  const API_PREFIX = `${BASE.replace(/\/+$/, "")}/api`;

  return {
    base: BASE,
    plugins: [react(), tailwindcss()],
    server: {
      host: "127.0.0.1",
      port: 5173,
      strictPort: true,
      allowedHosts: ["localhost", "127.0.0.1", "ids.diredawa.et"],
      proxy: {
        // Dev only: /trading/api/<path> -> http://127.0.0.1:8000/<path>
        [API_PREFIX]: {
          target: BACKEND,
          changeOrigin: true,
          ws: true,
          rewrite: (path) => path.slice(API_PREFIX.length) || "/",
        },
      },
    },
    build: {
      outDir: "dist",
      sourcemap: false,
      chunkSizeWarningLimit: 1200,
    },
  };
});
