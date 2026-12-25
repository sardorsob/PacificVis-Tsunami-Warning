import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile, readdir } from "node:fs/promises";
import { gunzipSync } from "node:zlib";

const root = new URL("../dist-arcade/", import.meta.url);
const read = name => readFile(new URL(name, root));
const sha = data => createHash("sha256").update(data).digest("hex");
const index = await readFile(new URL("../atlas/screened.json", import.meta.url));
assert.equal(sha(index), "bc4b4fdfa9ae61e4a219ffa66773cd72263c3ec0e3e7acb2c558a19998c60ad9");
const { events, pins } = JSON.parse(index);
const maps = events.flatMap(e => e.modes.map(mode => e.id + "." + mode + ".bin"));
assert.equal(new Set(events.map(e => e.id)).size, 49);
assert.equal(maps.length, 211);
assert.deepEqual(maps.sort(), Object.keys(pins).sort());

const entries = await readdir(root, { withFileTypes: true });
const expected = new Set([...maps, "index.html", "demos.html", "atlas-card.png", "credits.html"]);
const generated = ["demos.js", "demos.css", "land-50m.js", "borders-50m.js", "relief.webp"];
for (const file of entries) {
  assert(file.isFile(), file.name);
  if (expected.delete(file.name)) continue;
  const key = file.name.replace(/-[\w-]{8}(?=\.(js|css|webp)$)/, "");
  const pos = generated.indexOf(key);
  assert(pos >= 0, "Unexpected output: " + file.name);
  generated.splice(pos, 1);
}
assert.deepEqual([...expected, ...generated], []);
assert.deepEqual(await read("index.html"), await read("demos.html"));
for (const name of maps) {
  const size = name.endsWith(".depth.bin") ? 600 * 420 * 5 : 860 * 425 * 9;
  const decoded = gunzipSync(await read(name), { maxOutputLength: size });
  assert.equal(decoded.length, size, name);
  assert.equal(sha(decoded), pins[name], name);
}
console.log("Verified public-only output, 49 events and 211 map checksums.");
