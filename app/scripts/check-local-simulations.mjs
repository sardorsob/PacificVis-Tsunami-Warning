import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { access, copyFile, mkdir, mkdtemp, readFile, realpath, rename, rm, symlink, writeFile } from "node:fs/promises";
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
const gridEvent = "us10006jbi";
const gridIndex = "artifacts/eda/story/grid-sensitivity-v1/index.json";
const gridDirectory = "data/interim/scale-v1/approved";
const extraGridIds = ["usp0008mdk", "usp000d3ka", "usp000d3mb", "usp000dt25",
  "usp000j3mq", "usp000jeag", "usc000f40j"];
const gridIndexFor = id => id === gridEvent ? gridIndex : join(dirname(gridIndex), id, "index.json");
const gridName = (id, pair) => `${id}.${pair}.bin`;
const gridUrl = (id, pair) => `/__local-grid-pairs/${gridName(id, pair)}`;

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

test("unreviewed grid pairs fail closed on the local route and cannot become a browser allowlist", async t => {
  const root = await fixture(t);
  const index = join(root, gridIndex);
  const name = gridName(gridEvent, "scale");
  const file = join(root, gridDirectory, name);
  const bytes = Buffer.alloc(20_468_000);
  await mkdir(dirname(index), { recursive: true });
  await mkdir(dirname(file), { recursive: true });
  await writeFile(file, bytes);
  await writeFile(index, JSON.stringify({
    schema_version: 1, event: { id: gridEvent }, cohort: [gridEvent], width: 1720, height: 850,
    record: { stride_bytes: 14, byte_order: "little-endian" },
    pairs: { scale: { file: name, byte_length: bytes.length,
      sha256: createHash("sha256").update(bytes).digest("hex") } },
  }));
  const appRoot = join(root, "app");
  const config = await resolveConfig({ root: appRoot, configFile: app + "vite.samples.config.ts",
    logLevel: "silent" }, "serve");
  assert.equal(config.define?.__LOCAL_GRID_PAIRS__, undefined);
  const base = await start(t, appRoot);
  const response = await fetch(new URL(gridUrl(gridEvent, "scale"), base));
  assert.equal(response.status, 404);
  assert.equal(response.headers.get("cache-control"), "no-store");
  assert.equal(response.headers.get("cross-origin-resource-policy"), "same-origin");
  assert.equal((await fetch(new URL(`/@fs${file}`, base))).status, 403);
});

test("pinned Gisborne grid pairs are served; altered files and symlinks fail closed", async t => {
  const sourceIndex = join(app, "..", gridIndex);
  const index = await readFile(sourceIndex).catch(() => undefined);
  if (!index) return t.skip("the reviewed grid index is not present");
  const files = ["scale", "product"].map(pair => join(app, "..", gridDirectory, gridName(gridEvent, pair)));
  if (!(await Promise.all(files.map(file => access(file).then(() => true, () => false)))).every(Boolean))
    return t.skip("the reviewed local grid files are not staged");

  const root = await fixture(t);
  const indexFile = join(root, gridIndex);
  const directory = join(root, gridDirectory);
  await mkdir(dirname(indexFile), { recursive: true });
  await mkdir(directory, { recursive: true });
  await writeFile(indexFile, index);
  for (const [i, pair] of ["scale", "product"].entries())
    await copyFile(files[i], join(directory, gridName(gridEvent, pair)));

  const options = { root: join(root, "app"), configFile: app + "vite.samples.config.ts", logLevel: "silent" };
  const config = await resolveConfig(options, "serve");
  const { pairs } = JSON.parse(index);
  assert.deepEqual(JSON.parse(config.define.__LOCAL_GRID_PAIRS__), ["scale", "product"].map(pair => ({
    eventId: gridEvent, pair, sha256: pairs[pair].sha256,
  })));
  for (const other of [
    await resolveConfig({ ...options, server: { host: true } }, "serve"),
    await resolveConfig(options, "build", "production", "production"),
    await resolveConfig(options, "serve", "production", "production", true),
    await resolveConfig({ ...options, configFile: app + "vite.config.ts" }, "serve"),
  ]) {
    assert.equal(other.define?.__LOCAL_GRID_PAIRS__, undefined);
  }

  const base = await start(t, options.root);
  const selected = gridUrl(gridEvent, "scale");
  const get = (url, options) => fetch(new URL(url, base), options);
  for (const pair of ["scale", "product"]) {
    const response = await get(gridUrl(gridEvent, pair));
    assert.equal(response.status, 200, pair);
    assert.equal(response.headers.get("content-type"), "application/octet-stream");
    assert.equal(response.headers.get("content-length"), "20468000");
    assert.equal(response.headers.get("cache-control"), "no-store");
    assert.equal(response.headers.get("cross-origin-resource-policy"), "same-origin");
    assert.equal(createHash("sha256").update(Buffer.from(await response.arrayBuffer())).digest("hex"),
      pairs[pair].sha256);
  }
  for (const [url, method] of [
    [gridUrl("unknown", "scale"), "GET"], [gridUrl(gridEvent, "raw"), "GET"],
    [selected + "?extra", "GET"], [selected, "HEAD"], [selected, "POST"],
  ]) assert.equal((await get(url, { method })).status, 404, `${method} ${url}`);
  for (const options of [
    { path: selected, headers: { Host: "192.0.2.1" } },
    { path: "/__local-grid-pairs/../" + gridName(gridEvent, "scale") },
  ]) {
    const status = await new Promise((resolve, reject) => {
      request(new URL(base), options, response => {
        response.resume();
        resolve(response.statusCode);
      }).on("error", reject).end();
    });
    assert.equal(status, 404);
  }

  const file = join(directory, gridName(gridEvent, "scale"));
  assert.equal((await get(`/@fs${file}`)).status, 403);
  await writeFile(indexFile, Buffer.concat([index, Buffer.from("\n")]));
  assert.equal((await get(selected)).status, 404);
  await writeFile(indexFile, index);

  const bytes = await readFile(file);
  bytes[0] ^= 1;
  await writeFile(file, bytes);
  assert.equal((await get(selected)).status, 404);
  await copyFile(files[0], file);

  const renamedFile = join(root, "checked.bin");
  await rename(file, renamedFile);
  await symlink(renamedFile, file);
  assert.equal((await get(selected)).status, 404);
  await rm(file);
  await rename(renamedFile, file);

  const renamedDirectory = join(root, "checked");
  await rename(directory, renamedDirectory);
  await symlink(renamedDirectory, directory, "dir");
  assert.equal((await get(selected)).status, 404);
  assert.equal((await resolveConfig(options, "serve")).define?.__LOCAL_GRID_PAIRS__, undefined);
});

test("all eight local diagnostics advertise and serve only their own checked pairs", async t => {
  const ownPairs = [];
  for (const id of [gridEvent, ...extraGridIds]) {
    const index = await readFile(join(app, "..", gridIndexFor(id)), "utf8").catch(() => undefined);
    if (!index) return t.skip("the complete reviewed grid index set is not present");
    const { event, pairs } = JSON.parse(index);
    assert.equal(event.id, id);
    for (const pair of ["scale", "product"]) {
      if (!await access(join(app, "..", gridDirectory, gridName(id, pair))).then(() => true, () => false))
        return t.skip("the complete reviewed local grid file set is not staged");
      assert.equal(pairs[pair].file, gridName(id, pair));
      ownPairs.push({ eventId: id, pair, sha256: pairs[pair].sha256 });
    }
  }
  const config = await resolveConfig({ root: app, configFile: app + "vite.samples.config.ts",
    logLevel: "silent" }, "serve");
  assert.deepEqual(JSON.parse(config.define?.__LOCAL_GRID_PAIRS__ ?? "[]"), ownPairs);
  const base = await start(t);
  for (const { eventId, pair, sha256 } of ownPairs) {
    const response = await fetch(new URL(gridUrl(eventId, pair), base));
    assert.equal(response.status, 200, `${eventId} ${pair}`);
    assert.equal(createHash("sha256").update(Buffer.from(await response.arrayBuffer())).digest("hex"), sha256);
  }
});

test("partial staging and changes to one Shingū index do not affect the other diagnostic", async t => {
  const first = "usp000d3ka";
  const second = "usp000d3mb";
  const pairs = [[first, "scale"], [second, "product"]];
  const gridFileFor = (id, pair) => join(gridDirectory, gridName(id, pair));
  const paths = [...[first, second].map(gridIndexFor), ...pairs.map(([id, pair]) => gridFileFor(id, pair))];
  const wrongEventBytes = gridFileFor(second, "scale");
  const fromRepo = path => join(app, "..", path);
  if (!(await Promise.all([...paths, wrongEventBytes].map(path =>
    access(fromRepo(path)).then(() => true, () => false)))).every(Boolean))
    return t.skip("the reviewed Shingū indices and local files are not staged");

  const root = await fixture(t);
  for (const path of paths) {
    const destination = join(root, path);
    await mkdir(dirname(destination), { recursive: true });
    await copyFile(fromRepo(path), destination);
  }
  const options = { root: join(root, "app"), configFile: app + "vite.samples.config.ts", logLevel: "silent" };
  const config = await resolveConfig(options, "serve");
  const advertised = JSON.parse(config.define?.__LOCAL_GRID_PAIRS__ ?? "[]");
  assert.deepEqual(advertised.map(({ eventId, pair }) => [eventId, pair]), pairs);

  const base = await start(t, options.root);
  const get = (id, pair) => fetch(new URL(gridUrl(id, pair), base));
  for (const [i, [id, pair]] of pairs.entries()) {
    const missing = pair === "scale" ? "product" : "scale";
    assert.equal((await get(id, missing)).status, 404, `${id} ${missing} was not staged`);
    const response = await get(id, pair);
    assert.equal(response.status, 200, `${id} ${pair}`);
    assert.equal(createHash("sha256").update(Buffer.from(await response.arrayBuffer())).digest("hex"),
      advertised[i].sha256);
  }
  assert.equal((await get(gridEvent, "scale")).status, 404, "pilot not staged");
  assert.equal((await get("usp0007jcu", "scale")).status, 404, "unrelated simulation event");
  assert.equal((await fetch(new URL(gridUrl(first, "scale") + "?extra", base))).status, 404);

  // A reviewed index is not interchangeable with another event's reviewed index.
  const firstIndex = join(root, gridIndexFor(first));
  const secondIndex = join(root, gridIndexFor(second));
  await copyFile(secondIndex, firstIndex);
  assert.equal((await get(first, "scale")).status, 404);
  assert.equal((await get(second, "product")).status, 200, "checked independently of the first index");
  const changed = await resolveConfig(options, "serve");
  assert.deepEqual(JSON.parse(changed.define.__LOCAL_GRID_PAIRS__), [advertised[1]]);

  await copyFile(fromRepo(gridIndexFor(first)), firstIndex);
  await copyFile(fromRepo(wrongEventBytes), join(root, gridFileFor(first, "scale")));
  assert.equal((await get(first, "scale")).status, 404, "another event's checked bytes are not accepted");
});
