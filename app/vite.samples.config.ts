import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { readFile } from "node:fs/promises";
import { join } from "node:path";

export default defineConfig({
  plugins: [react(), {
    name: "station-archive-bytes",
    configureServer({ middlewares, config }) {
      // Vite otherwise sends .gz as HTTP compression. The manifest hashes the archive itself.
      middlewares.use(async (req, res, next) => {
        const path = req.url?.split("?")[0];
        if (!path || !/^\/data\/records-[\w-]+\/stations\/[\w-]+\.csv\.gz$/.test(path)
            || (req.method !== "GET" && req.method !== "HEAD")) return next();
        try {
          const bytes = await readFile(join(config.publicDir, path));
          res.writeHead(200, { "Content-Type": "application/octet-stream", "Content-Length": bytes.length, "Cache-Control": "no-store" });
          res.end(bytes);
        } catch (error) {
          next(error);
        }
      });
    },
  }],
  publicDir: "demo-public",
  server: { host: "127.0.0.1", open: "/samples.html?sample=paired-atlas" },
  build: {
    outDir: "dist/samples",
    rollupOptions: { input: ["samples.html", "demos.html"] },
  },
});
