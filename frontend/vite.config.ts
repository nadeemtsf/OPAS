import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  build: {
    // The globe chunk (Three.js + react-globe.gl) is ~1.8 MB but is lazy-loaded
    // after the UI shell renders, so it doesn't block first paint.
    chunkSizeWarningLimit: 2000,
  },
});
