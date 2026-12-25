import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { devFiles } from "./dev-files.ts";

export default defineConfig(({ isPreview }) => ({
  appType: isPreview ? "mpa" : "spa",
  plugins: [react()],
  server: { fs: devFiles },
  publicDir: "../public",
}));
