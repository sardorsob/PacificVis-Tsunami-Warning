import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { access, copyFile, mkdir, mkdtemp, readFile, realpath, rm, writeFile } from "node:fs/promises";
import { request } from "node:http";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { createServer, resolveConfig } from "vite";

const app = fileURLToPath(new URL("../", import.meta.url));
const path = "/__local-simulations/usp0007jcu.png";
const manifest = "artifacts/eda/story/tsusy-validation-v1/pixels.csv";
const travelManifest = "artifacts/eda/story/travel-time-v1/pixels.csv";
const travelDir = "data/interim/travel-time-v1/ten-minute";
const travelUrl = id => `/__local-simulations/${id}.png`;

async function start(t, root = app, host = "127.0.0.1") {
  const server = await createServer({ root, configFile: app + "vite.samples.config.ts",
    server: { host, port: 0, open: false, ws: false }, logLevel: "silent" });
  t.after(() => server.close());
  await server.listen();
  return server.resolvedUrls.local[0];
}

async function fixture(t) {
  const root = await realpath(await mkdtemp(join(tmpdir(), "atlas-samples-")));
  t.after(() => rm(root, { recursive: true, force: true }));
  await mkdir(join(root, "app"));
  await writeFile(join(root, "package.json"), '{"workspaces":["app"]}');
  return root;
}

test("the local atlas receives the checked grayscale PNG bytes", async t => {
  if (!await access(new URL("../../data/interim/tsusy-player/usp0007jcu.png", import.meta.url))
    .then(() => true, () => false)) return t.skip("local simulation bytes are not generated");

  const response = await fetch(new URL(path, await start(t)));
  assert.equal(response.status, 200);
  assert.equal(response.headers.get("content-type"), "image/png");
  assert.equal(response.headers.get("cache-control"), "no-store");
  assert.equal(createHash("sha256").update(Buffer.from(await response.arrayBuffer())).digest("hex"),
    "0f30ef3def6293834131d234d301bfc3c1ac1715f0e6852dd80efa0d17814e83");
});

test("all 33 local scenarios return their independently pinned PNG hashes", async t => {
  const csv = await readFile(join(app, "..", manifest), "utf8");
  const rows = csv.trimEnd().split("\n").slice(1).map(row => row.split(",", 6));
  if (!(await Promise.all(rows.map(([, , , , name]) =>
    access(join(app, "../data/interim/tsusy-player", name)).then(() => true, () => false)))).every(Boolean))
    return t.skip("the complete local simulation set is not generated");

  const base = await start(t);
  assert.equal(rows.length, 33);
  for (const [id, , , , , pin] of rows) {
    const result = await fetch(new URL(`/__local-simulations/${id}.png`, base));
    assert.equal(result.headers.get("content-type"), "image/png", id);
    assert.equal(createHash("sha256").update(Buffer.from(await result.arrayBuffer())).digest("hex"), pin, id);
  }
});

test("all eight checked travel estimates are separately advertised and return pinned PNGs", async t => {
  const csv = await readFile(join(app, "..", travelManifest), "utf8").catch(() => undefined);
  if (!csv) return t.skip("the reviewed local travel manifest is not present");
  assert.equal(createHash("sha256").update(csv).digest("hex"),
    "bfd5350c3f5093f274982141fb4997fbf40af42a49b0332475470b95923906fb");
  const rows = csv.trimEnd().split("\n").slice(1).map(row => row.split(",", 2));
  assert.equal(rows.length, 8);
  if (!(await Promise.all(rows.map(([id]) =>
    access(join(app, "..", travelDir, `${id}.png`)).then(() => true, () => false)))).every(Boolean))
    return t.skip("the complete local travel estimate set is not generated");

  const config = await resolveConfig({ root: app, configFile: app + "vite.samples.config.ts",
    logLevel: "silent" }, "serve");
  const ids = rows.map(([id]) => id);
  assert.deepEqual(JSON.parse(config.define.__LOCAL_TRAVEL_IDS__), ids);
  assert.ok(JSON.parse(config.define.__LOCAL_SIMULATION_IDS__).every(id => !ids.includes(id)));
  const base = await start(t);
  for (const [id, pin] of rows) {
    const response = await fetch(new URL(travelUrl(id), base));
    assert.equal(response.status, 200, id);
    assert.equal(response.headers.get("content-type"), "image/png", id);
    assert.equal(response.headers.get("cache-control"), "no-store", id);
    assert.equal(response.headers.get("cross-origin-resource-policy"), "same-origin", id);
    assert.equal(createHash("sha256").update(Buffer.from(await response.arrayBuffer())).digest("hex"), pin, id);
  }
});

test("the local route rejects unverified bytes, unknown IDs, non-exact URLs and non-GET requests", async t => {
  const root = await fixture(t);
  const fixtureManifest = join(root, manifest);
  const bytesDir = join(root, "data/interim/tsusy-player");
  await mkdir(dirname(fixtureManifest), { recursive: true });
  await mkdir(bytesDir, { recursive: true });
  await copyFile(join(app, "..", manifest), fixtureManifest);
  await writeFile(join(bytesDir, "usp0007jcu.png"), "not the reviewed PNG");
  await writeFile(join(bytesDir, "unknown.png"), "not a reviewed scenario");
  const base = await start(t, join(root, "app"));
  for (const [url, method] of [
    [path, "GET"], ["/__local-simulations/unknown.png", "GET"], [path + "?extra", "GET"],
    ["/__local-simulations/index.html", "GET"], [path, "HEAD"], [path, "POST"],
  ]) assert.equal((await fetch(new URL(url, base), { method })).status, 404, `${method} ${url}`);
});

test("a non-loopback HTTP Host is refused even on a loopback connection", async t => {
  const base = await start(t);
  for (const url of [path, travelUrl("usp000d3ka")]) {
    const status = await new Promise((resolve, reject) => {
      request(new URL(url, base), { headers: { Host: "192.0.2.1" } }, response => {
        response.resume();
        resolve(response.statusCode);
      }).on("error", reject).end();
    });
    assert.equal(status, 404, url);
  }
});

test("Vite dev cannot serve the raw inputs, unchecked PNGs or original player as files", async t => {
  const root = await fixture(t);
  const base = await start(t, join(root, "app"));
  for (const name of ["data/raw/fixture.dat", "data/interim/tsusy-player/usp0007jcu.png",
    "data/interim/tsusy-player/index.html", `${travelDir}/usp000d3ka.png`]) {
    const file = join(root, name);
    await mkdir(dirname(file), { recursive: true });
    await writeFile(file, "not for serving");
    assert.equal((await fetch(new URL(`/@fs${file}`, base))).status, 403, name);
  }
});

test("the browser allowlist is exactly the checked event IDs, only in loopback samples dev", async () => {
  const config = { root: app, configFile: app + "vite.samples.config.ts", logLevel: "silent" };
  const checked = await readFile(join(app, "..", manifest), "utf8");
  const ids = checked.trimEnd().split("\n").slice(1).map(row => row.split(",", 1)[0]);
  assert.equal(ids.length, 33);
  const resolved = await resolveConfig(config, "serve");
  assert.deepEqual(JSON.parse(resolved.define.__LOCAL_SIMULATION_IDS__), ids);
  for (const other of [
    await resolveConfig({ ...config, server: { host: true } }, "serve"),
    await resolveConfig(config, "build", "production", "production"),
    await resolveConfig(config, "serve", "production", "production", true),
    await resolveConfig({ ...config, configFile: app + "vite.config.ts" }, "serve"),
  ]) {
    assert.equal(other.define?.__LOCAL_SIMULATION_IDS__, undefined);
    assert.equal(other.define?.__LOCAL_TRAVEL_IDS__, undefined);
  }
});

test("an altered audit cannot define browser IDs or admit a simulation", async t => {
  const root = await fixture(t);
  const csv = join(root, manifest);
  await mkdir(dirname(csv), { recursive: true });
  await writeFile(csv, (await readFile(join(app, "..", manifest), "utf8")) + "\n");
  const config = await resolveConfig({ root: join(root, "app"),
    configFile: app + "vite.samples.config.ts", logLevel: "silent" }, "serve");
  assert.equal(config.define?.__LOCAL_SIMULATION_IDS__, undefined);
  assert.equal(config.define?.__LOCAL_TRAVEL_IDS__, undefined);
  assert.equal((await fetch(new URL(path, await start(t, join(root, "app"))))).status, 404);
});

test("travel estimates omit missing or changed files, and recheck both pins on every request", async t => {
  const id = "usp000d3ka";
  const source = join(app, "..", travelDir, `${id}.png`);
  const csv = await readFile(join(app, "..", travelManifest)).catch(() => undefined);
  if (!csv || !await access(source).then(() => true, () => false))
    return t.skip("reviewed local travel metadata and bytes are not generated");

  const root = await fixture(t);
  const checked = join(root, travelManifest);
  const bytes = join(root, travelDir, `${id}.png`);
  await mkdir(dirname(checked), { recursive: true });
  await mkdir(dirname(bytes), { recursive: true });
  await writeFile(checked, csv);
  await copyFile(source, bytes);
  await writeFile(join(dirname(bytes), "usp000d3mb.png"), "modified PNG");
  const options = { root: join(root, "app"), configFile: app + "vite.samples.config.ts", logLevel: "silent" };
  const original = await resolveConfig(options, "serve");
  assert.deepEqual(JSON.parse(original.define.__LOCAL_TRAVEL_IDS__), [id]);
  assert.equal(original.define?.__LOCAL_SIMULATION_IDS__, undefined);
  const base = await start(t, options.root);
  assert.equal((await fetch(new URL(travelUrl(id), base))).status, 200);
  for (const [url, method] of [
    [travelUrl("usp000d3mb"), "GET"], [travelUrl("usp0008mdk"), "GET"],
    [travelUrl(id) + "?extra", "GET"], [travelUrl(id), "HEAD"], [travelUrl(id), "POST"],
  ]) assert.equal((await fetch(new URL(url, base), { method })).status, 404, `${method} ${url}`);

  await writeFile(bytes, "modified after startup");
  assert.equal((await fetch(new URL(travelUrl(id), base))).status, 404);
  const withoutValidFile = await resolveConfig(options, "serve");
  assert.equal(withoutValidFile.define?.__LOCAL_TRAVEL_IDS__, undefined);
  await copyFile(source, bytes);
  assert.equal((await fetch(new URL(travelUrl(id), base))).status, 200);

  await writeFile(checked, Buffer.concat([csv, Buffer.from("\n")]));
  assert.equal((await fetch(new URL(travelUrl(id), base))).status, 404);
  const withoutValidManifest = await resolveConfig(options, "serve");
  assert.equal(withoutValidManifest.define?.__LOCAL_TRAVEL_IDS__, undefined);
});
