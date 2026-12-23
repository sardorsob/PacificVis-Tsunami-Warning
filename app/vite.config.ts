import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { devFiles } from "./dev-files";

export default defineConfig({
  plugins: [react()],
  server: { fs: devFiles },
  publicDir: "../public",
});
