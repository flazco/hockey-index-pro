import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  build: {
    rollupOptions: {
      output: {
        manualChunks: {
          "vendor-react": ["react", "react-dom"],
          "vendor-icons": ["lucide-react"],
        },
      },
    },
  },
  server: {
    proxy: {
      "/nhl-assets": {
        target: "https://assets.nhle.com",
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/nhl-assets/, ""),
      },
    },
  },
});