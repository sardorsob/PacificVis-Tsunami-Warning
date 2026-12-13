import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { createServer } from "vite";

test("the atlas receives the original gzip bytes before verifying and decoding a station", async t => {
  const root = fileURLToPath(new URL("../", import.meta.url));
  const server = await createServer({ root, configFile: root + "vite.samples.config.ts",
    server: { host: "127.0.0.1", port: 0, open: false, hmr: false }, logLevel: "error" });
  t.after(() => server.close());
  await server.listen();
  const path = "data/records-us20003k7a-v1/stations/1617760.csv.gz";
  const response = await fetch(new URL(path, server.resolvedUrls.local[0]));
  assert.equal(response.status, 200);
  assert.equal(response.headers.get("content-encoding"), null);
  assert.deepEqual(Buffer.from(await response.arrayBuffer()), await readFile(root + "demo-public/" + path));
});
