import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/events": "http://localhost:8000",
      "/commits": "http://localhost:8000",
      "/config": "http://localhost:8000",
      "/hook": "http://localhost:8000",
    },
  },
});
