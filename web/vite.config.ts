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
          "bruins-modules": [
            "./src/modules/bruins_war_room/Vault1924Module.tsx",
            "./src/modules/bruins_war_room/ChemistryLabModule.tsx",
          ],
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