import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { devFiles } from "./dev-files.ts";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { createHash } from "node:crypto";
import { localSimulations } from "./local-simulations.ts";

export default defineConfig({
  plugins: [react(), localSimulations(), {
    name: "atlas-landing",
    configureServer({ middlewares }) {
      middlewares.use((req, res, next) => {
        const url = req.url ?? "";
        if ((req.method !== "GET" && req.method !== "HEAD") || (url !== "/" && !url.startsWith("/?"))) return next();
        // Let the atlas router handle plain visits, shared links and tour steps.
        res.writeHead(302, { Location: "/demos.html" + url.slice(1) }).end();
      });
    },
  }, {
    name: "reviewed-archive-summary",
    enforce: "pre",
    async load(id) {
      const jma = id.endsWith("/artifacts/releases/story-jma-replay-v1.json");
      if (!jma && !id.endsWith("/artifacts/releases/story-recovered-evidence-v1.json")) return;
      const data = await readFile(id);
      if (createHash("sha256").update(data).digest("hex") !==
          (jma ? "a207e1da7ffde6ec5682da7e435a382329d4556b008f760c222aa517fd365277" : "f3916aefc79edf7607d6514c42a09501b54a9583a390d45e12af40fa5f8aa30a"))
        throw new Error("Archive summary differs from the reviewed release");
      return data.toString("utf8");
    },
  }, {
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
  server: {
    host: "127.0.0.1",
    open: "/demos.html",
    fs: devFiles,
  },
  build: {
    outDir: "dist/samples",
    rollupOptions: { input: ["samples.html", "demos.html"] },
  },
});
