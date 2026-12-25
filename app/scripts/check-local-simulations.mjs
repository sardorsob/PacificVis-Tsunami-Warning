import assert from "node:assert/strict";
import { devFiles } from "../dev-files.ts";
import { createHash } from "node:crypto";
import { access, copyFile, mkdir, mkdtemp, readFile, realpath, rename, rm, symlink, writeFile } from "node:fs/promises";
import { request } from "node:http";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath, pathToFileURL } from "node:url";
import { createServer, resolveConfig } from "vite";

const app = fileURLToPath(new URL("../", import.meta.url));
const path = "/__local-simulations/usp0007jcu.png";
const manifest = "artifacts/eda/story/tsusy-validation-v1/pixels.csv";
const travelManifest = "artifacts/eda/story/travel-time-v1/pixels.csv";
const travelDir = "data/interim/travel-time-v1/ten-minute";
const travelUrl = id => `/__local-simulations/${id}.png`;
const gridEvent = "us10006jbi";
const gridIndex = "artifacts/eda/story/grid-sensitivity-v1/index.json";
const scenarioIndex = "artifacts/eda/story/grid-scenarios-v1/index.json";
const bathymetryIndex = "artifacts/eda/story/grid-bathymetry-v1/index.json";
const northIndex = "artifacts/eda/story/grid-north-v1/index.json";
const gridDirectory = "data/interim/scale-v1/approved";
const extraGridIds = ["usp0008mdk", "usp000d3ka", "usp000d3mb", "usp000dt25",
  "usp000j3mq", "usp000jeag", "usc000f40j"];
const gridIndexFor = id => id === gridEvent ? gridIndex : join(dirname(gridIndex), id, "index.json");
const gridName = (id, pair) => `${id}.${pair}.bin`;
const gridUrl = (id, pair) => `/__local-grid-pairs/${gridName(id, pair)}`;

// Node runs after hooks in registration order. Close all Vite servers before
// removing their fixture, including when a test starts more than one server.
const cleanups = new WeakMap();
function defer(t, action) {
  if (!cleanups.has(t)) {
    const stack = new AsyncDisposableStack();
    cleanups.set(t, stack);
    t.after(() => stack.disposeAsync());
  }
  cleanups.get(t).defer(action);
}

async function start(t, root = app, host = "127.0.0.1", config = "vite.samples.config.ts") {
  const server = await createServer({ root, configFile: app + config,
    server: { host, port: 0, open: false, ws: false }, logLevel: "silent" });
  defer(t, () => server.close());
  await server.listen();
  return server.resolvedUrls.local[0];
}

async function fixture(t) {
  const root = await realpath(await mkdtemp(join(tmpdir(), "atlas-samples-")));
  defer(t, () => rm(root, { recursive: true, force: true }));
  await mkdir(join(root, "app"));
  await writeFile(join(root, "package.json"), '{"type":"module","workspaces":["app"]}');
  return root;
}

test("the atlas opens on All events without forcing an event or tour", async t => {
  const config = await resolveConfig({ root: app, configFile: app + "vite.samples.config.ts", logLevel: "silent" }, "serve");
  assert.equal(config.server.open, "/demos.html");
  const base = await start(t);
  const root = await fetch(base, { redirect: "manual" });
  assert.equal(root.status, 302);
  assert.equal(root.headers.get("location"), "/demos.html");
  assert.equal((await fetch(new URL(config.server.open, base))).status, 200);
  const deep = await fetch(new URL("/?view=paired", base), { redirect: "manual" });
  assert.equal(deep.headers.get("location"), "/demos.html?view=paired");
});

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
  for (const name of ["artifacts/eda/story/regional-qc-v1/audit.json",
    "artifacts/eda/story/regional-probes-v1/haida-baseline.csv", "data/raw/fixture.dat", "data/interim/tsusy-player/usp0007jcu.png",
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
  const { events: northEvents } = JSON.parse(await readFile(join(app, "..", northIndex), "utf8"));
  assert.deepEqual(northEvents.map(event => event.id), [gridEvent, ...extraGridIds].sort());
  for (const { id, pairs: { source } } of northEvents) {
    assert.equal(source.file, gridName(id, "source"));
    if (await access(join(app, "..", gridDirectory, source.file)).then(() => true, () => false))
      ownPairs.push({ eventId: id, pair: "source", sha256: source.sha256 });
  }
  const config = await resolveConfig({ root: app, configFile: app + "vite.samples.config.ts",
    logLevel: "silent" }, "serve");
  const legacy = new Set([gridEvent, ...extraGridIds]);
  assert.deepEqual(JSON.parse(config.define?.__LOCAL_GRID_PAIRS__ ?? "[]")
    .filter(({ eventId, pair }) => legacy.has(eventId) && pair !== "bathymetry" && pair !== "fine"), ownPairs);
  const base = await start(t);
  for (const { eventId, pair, sha256 } of ownPairs) {
    const response = await fetch(new URL(gridUrl(eventId, pair), base));
    assert.equal(response.status, 200, `${eventId} ${pair}`);
    assert.equal(createHash("sha256").update(Buffer.from(await response.arrayBuffer())).digest("hex"), sha256);
  }
});

test("all 93 staged independent comparisons match their receipts; mixed sources have no scale route", async t => {
  const { events } = JSON.parse(await readFile(join(app, "..", scenarioIndex), "utf8"));
  assert.equal(events.length, 32);
  const mixed = new Set(["official20100227063411530_30", "usp0009j4n", "usp000bbpf"]);
  for (const { id, pairs } of events) {
    assert.deepEqual(Object.keys(pairs).sort(), mixed.has(id) ? ["product", "source"] : ["product", "scale", "source"]);
    for (const pair of Object.keys(pairs)) {
      if (!await access(join(app, "..", gridDirectory, gridName(id, pair))).then(() => true, () => false))
        return t.skip("the complete local scenario batch is not staged");
    }
  }
  const base = await start(t);
  for (const { id, pairs } of events) {
    for (const [kind, receipt] of Object.entries(pairs)) {
      const response = await fetch(new URL(gridUrl(id, kind), base));
      assert.equal(response.status, 200, id + " " + kind);
      assert.equal(digest(Buffer.from(await response.arrayBuffer())), receipt.sha256);
    }
    if (mixed.has(id)) assert.equal((await fetch(new URL(gridUrl(id, "scale"), base))).status, 404);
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

const scenarioId = "official20110311054624120_30";
const otherScenario = "usp0007jcu";
const gridBytes = 20_468_000;
const digest = bytes => createHash("sha256").update(bytes).digest("hex");
const gridMeta = (id, pair, sha256) => ({ file: gridName(id, pair), byte_length: gridBytes, sha256 });

async function indexedGridFixture(t, makeEvents, kind = "scenario") {
  const root = await fixture(t);
  const indexPath = join(root, { north: northIndex, bathymetry: bathymetryIndex, scenario: scenarioIndex }[kind]);
  const directory = join(root, gridDirectory);
  await mkdir(dirname(indexPath), { recursive: true });
  await mkdir(directory, { recursive: true });
  const payload = Buffer.alloc(gridBytes, 23);
  const pin = digest(payload);
  const events = makeEvents(pin);
  const index = JSON.stringify({ schema_version: 1, width: 1720, height: 850, stride_bytes: 14,
    byte_order: "little-endian", events });
  await writeFile(indexPath, index);

  // Only the isolated fixture is re-pinned. Production has no test option to bypass its pin.
  const ts = await readFile(join(app, "local-simulations.ts"), "utf8");
  const isolated = join(root, "app", "local-simulations.ts");
  await writeFile(isolated, ts.replace(new RegExp(`^const ${kind}IndexPin = .*;$`, "m"),
    `const ${kind}IndexPin = "${digest(index)}";`));
  const { localSimulations } = await import(pathToFileURL(isolated).href);
  const options = { root: join(root, "app"), configFile: false, logLevel: "silent",
    plugins: [localSimulations()], server: { host: "127.0.0.1", port: 0, open: false, ws: false,
      fs: devFiles } };
  const stage = async (id, pair, contents = payload) => {
    const file = join(directory, gridName(id, pair));
    await writeFile(file, contents);
    return file;
  };
  const advertised = async (config = options) => JSON.parse(
    (await resolveConfig(config, "serve")).define?.__LOCAL_GRID_PAIRS__ ?? "[]");
  const listen = async () => {
    const server = await createServer(options);
    defer(t, () => server.close());
    await server.listen();
    return new URL(server.resolvedUrls.local[0]);
  };
  return { root, options, advertised, listen, indexPath, index, stage, pin };
}

test("the pinned scenario index serves exact kinds independently of staging and legacy pairs", async t => {
  const local = await indexedGridFixture(t, pin => [
    { id: scenarioId, pairs: { product: gridMeta(scenarioId, "product", pin),
      scale: gridMeta(scenarioId, "scale", pin), source: gridMeta(scenarioId, "source", pin) } },
    { id: otherScenario, pairs: { product: gridMeta(otherScenario, "product", pin) } },
  ]);
  const source = await local.stage(scenarioId, "source");
  await local.stage(scenarioId, "scale", Buffer.alloc(gridBytes));
  await local.stage(otherScenario, "product", Buffer.alloc(gridBytes - 1));
  await local.stage(otherScenario, "source"); // Exact valid bytes cannot add an unlisted kind.
  const legacyIndex = join(local.root, gridIndex);
  const legacyBinary = join(local.root, gridDirectory, gridName(gridEvent, "product"));
  const legacySource = join(app, "..", gridDirectory, gridName(gridEvent, "product"));
  const legacyStaged = await access(legacySource)
    .then(() => true, () => false);
  const expected = [];
  if (legacyStaged) {
    const original = await readFile(join(app, "..", gridIndex));
    await mkdir(dirname(legacyIndex), { recursive: true });
    await writeFile(legacyIndex, original);
    await copyFile(legacySource, legacyBinary);
    expected.push({ eventId: gridEvent, pair: "product", sha256: JSON.parse(original).pairs.product.sha256 });
  }
  expected.push({ eventId: scenarioId, pair: "source", sha256: local.pin, independent: true });
  assert.deepEqual(await local.advertised(), expected);
  assert.deepEqual(await local.advertised({ ...local.options, server: { host: true } }), []);
  for (const config of [
    await resolveConfig(local.options, "build", "production", "production"),
    await resolveConfig(local.options, "serve", "production", "production", true),
  ]) assert.equal(config.define?.__LOCAL_GRID_PAIRS__, undefined);

  const base = await local.listen();
  const get = (path, method = "GET") => fetch(new URL(path, base), { method });
  const selected = gridUrl(scenarioId, "source");
  let response = await get(selected);
  assert.equal(response.status, 200);
  assert.equal(response.headers.get("cache-control"), "no-store");
  assert.equal(response.headers.get("cross-origin-resource-policy"), "same-origin");
  assert.equal(response.headers.get("content-type"), "application/octet-stream");
  assert.equal(response.headers.get("content-length"), String(gridBytes));
  assert.equal(digest(Buffer.from(await response.arrayBuffer())), local.pin);
  for (const [url, method = "GET"] of [
    [gridUrl(scenarioId, "product")], [gridUrl(scenarioId, "scale")],
    [gridUrl(otherScenario, "product")], [gridUrl(otherScenario, "source")],
    [gridUrl(scenarioId, "Source")], [selected + "?extra"], [selected, "HEAD"], [selected, "POST"],
  ]) assert.equal((await get(url, method)).status, 404, `${method} ${url}`);
  assert.equal((await get(`/@fs${source}`)).status, 403);
  assert.equal((await get(`/@fs${local.indexPath}`)).status, 403);

  await symlink(source, join(local.root, gridDirectory, gridName(scenarioId, "product")));
  assert.equal((await get(gridUrl(scenarioId, "product"))).status, 404);
  await local.stage(otherScenario, "product");
  response = await get(gridUrl(otherScenario, "product"));
  assert.equal(response.status, 200, "one pair can be staged after startup");
  assert.equal(digest(Buffer.from(await response.arrayBuffer())), local.pin);
  assert.deepEqual(await local.advertised(), [...expected,
    { eventId: otherScenario, pair: "product", sha256: local.pin, independent: true }]);
  await local.stage(scenarioId, "source", Buffer.alloc(gridBytes));
  assert.equal((await get(selected)).status, 404, "exact-length payload changes are rejected");
  await local.stage(scenarioId, "source");
  await writeFile(local.indexPath, local.index + "\n");
  assert.equal((await get(selected)).status, 404, "the manifest is rechecked on request");
  if (legacyStaged) assert.equal((await get(gridUrl(gridEvent, "product"))).status, 200);
  assert.deepEqual(await local.advertised(), expected.filter(entry => entry.eventId === gridEvent));
});

test("an unapproved scenario manifest cannot admit bytes through the real config or Vite static files", async t => {
  const local = await indexedGridFixture(t, pin => [
    { id: scenarioId, pairs: { product: gridMeta(scenarioId, "product", pin) } },
  ]);
  await local.stage(scenarioId, "product");
  const base = await start(t, local.options.root);
  assert.equal((await fetch(new URL(gridUrl(scenarioId, "product"), base))).status, 404);
  assert.equal((await fetch(new URL(`/@fs${local.indexPath}`, base))).status, 403);
  const standard = await start(t, local.options.root, "127.0.0.1", "vite.config.ts");
  for (const file of [local.indexPath, join(local.options.root, "..", gridDirectory, gridName(scenarioId, "product"))]) {
    assert.equal((await fetch(new URL(`/@fs${file}`, standard))).status, 403);
  }
});

test("invalid or overlapping pinned scenario manifests fail closed as a whole", async t => {
  const good = (id, pin) => ({ id, pairs: { product: gridMeta(id, "product", pin) } });
  const invalid = [
    ["duplicate id", pin => good(scenarioId, pin)],
    ["legacy id", pin => good(gridEvent, pin)],
    ["unsafe id", pin => good("../bad", pin)],
    ["wrong id for file", pin => ({ ...good(otherScenario, pin), pairs: good(scenarioId, pin).pairs })],
    ["missing product", pin => ({ id: otherScenario, pairs: { source: gridMeta(otherScenario, "source", pin) } })],
    ["unknown kind", pin => ({ id: otherScenario, pairs: { ...good(otherScenario, pin).pairs, raw: {} } })],
    ["bad length", pin => ({ id: otherScenario,
      pairs: { product: { ...gridMeta(otherScenario, "product", pin), byte_length: 1 } } })],
    ["bad sha", () => good(otherScenario, "not-a-digest")],
  ];
  for (const [description, makeBad] of invalid) await t.test(description, async child => {
    const local = await indexedGridFixture(child, pin => [good(scenarioId, pin), makeBad(pin)]);
    await local.stage(scenarioId, "product");
    assert.deepEqual(await local.advertised(), []);
    const base = await local.listen();
    assert.equal((await fetch(new URL(gridUrl(scenarioId, "product"), base))).status, 404);
  });
});

const northFixtureEvents = pin => [gridEvent, ...extraGridIds].sort().map(id =>
  ({ id, pairs: { source: gridMeta(id, "source", pin) } }));

test("a checked legacy north pair is available by itself and has no independent clock", async t => {
  const local = await indexedGridFixture(t, northFixtureEvents, "north");
  const file = await local.stage(gridEvent, "source");
  await local.stage(scenarioId, "source"); // No unlisted event, even with correct bytes.
  assert.deepEqual(await local.advertised(), [{ eventId: gridEvent, pair: "source", sha256: local.pin }]);
  const base = await local.listen();
  const get = (path, options) => fetch(new URL(path, base), options);
  const url = gridUrl(gridEvent, "source");
  const response = await get(url);
  assert.equal(response.status, 200);
  assert.equal(response.headers.get("content-type"), "application/octet-stream");
  assert.equal(response.headers.get("content-length"), String(gridBytes));
  assert.equal(response.headers.get("cache-control"), "no-store");
  assert.equal(response.headers.get("cross-origin-resource-policy"), "same-origin");
  assert.equal(digest(Buffer.from(await response.arrayBuffer())), local.pin);
  for (const denied of [gridUrl(gridEvent, "scale"), gridUrl(gridEvent, "product"),
    gridUrl(extraGridIds[0], "source"), gridUrl(scenarioId, "source"), `${url}?extra`]) {
    assert.equal((await get(denied)).status, 404, denied);
  }
  assert.equal((await get(url, { method: "HEAD" })).status, 404);
  assert.equal((await get(`/@fs${file}`)).status, 403);
  assert.equal((await get(`/@fs${local.indexPath}`)).status, 403);
  const standard = await start(t, local.options.root, "127.0.0.1", "vite.config.ts");
  assert.equal((await fetch(new URL(`/@fs${local.indexPath}`, standard))).status, 403);

  await local.stage(gridEvent, "source", Buffer.alloc(gridBytes, 1));
  assert.equal((await get(url)).status, 404);
  assert.deepEqual(await local.advertised(), []);
  await local.stage(gridEvent, "source");
  const moved = join(local.root, "north.bin");
  await rename(file, moved);
  await symlink(moved, file);
  assert.equal((await get(url)).status, 404);
  await rm(file);
  await rename(moved, file);
  await writeFile(local.indexPath, local.index + "\n");
  assert.equal((await get(url)).status, 404);
  await rm(local.indexPath);
  assert.equal((await get(url)).status, 404);
});

test("pinned north metadata must be the exact legacy cohort with source only", async t => {
  const bad = [
    ["missing ID", events => events.pop()],
    ["non-legacy ID", events => { events[1].id = scenarioId; }],
    ["duplicate", events => { events[1] = events[0]; }],
    ["wrong order", events => events.reverse()],
    ["extra kind", events => { events[1].pairs.scale = events[1].pairs.source; }],
    ["wrong file", events => { events[1].pairs.source.file = gridName(gridEvent, "source"); }],
  ];
  for (const [description, mutate] of bad) await t.test(description, async child => {
    const local = await indexedGridFixture(child, pin => {
      const events = northFixtureEvents(pin);
      mutate(events);
      return events;
    }, "north");
    await local.stage(gridEvent, "source");
    assert.deepEqual(await local.advertised(), []);
    assert.equal((await fetch(new URL(gridUrl(gridEvent, "source"), await local.listen()))).status, 404);
  });
});

test("bathymetry eligibility exactly matches the 37 reviewed scale events", async t => {
  const { events } = JSON.parse(await readFile(join(app, "..", bathymetryIndex), "utf8"));
  const { events: scenarios } = JSON.parse(await readFile(join(app, "..", scenarioIndex), "utf8"));
  const legacy = [gridEvent, ...extraGridIds];
  const eligible = [...legacy, ...scenarios.filter(e => e.pairs.scale).map(e => e.id)].sort();
  assert.equal(eligible.length, 37);
  assert.deepEqual(events.map(e => e.id), eligible);
  const config = await resolveConfig({ root: app, configFile: app + "vite.samples.config.ts", logLevel: "silent" }, "serve");
  const entries = JSON.parse(config.define?.__LOCAL_GRID_PAIRS__ ?? "[]").filter(e => !e.alternative && e.pair === "bathymetry");
  const base = await start(t);
  const expected = [];
  for (const { id, pairs: { bathymetry } } of events) {
    assert.deepEqual(bathymetry.file, gridName(id, "bathymetry"));
    const response = await fetch(new URL(gridUrl(id, "bathymetry"), base));
    if (!await access(join(app, "..", gridDirectory, bathymetry.file)).then(() => true, () => false)) {
      assert.equal(response.status, 404);
      continue;
    }
    assert.equal(response.status, 200, id);
    assert.equal(digest(Buffer.from(await response.arrayBuffer())), bathymetry.sha256);
    expected.push({ eventId: id, pair: "bathymetry", sha256: bathymetry.sha256,
      ...(legacy.includes(id) ? {} : { independent: true }) });
  }
  assert.deepEqual(entries, expected);
  for (const id of [otherScenario, ...scenarios.filter(e => !e.pairs.scale).map(e => e.id)])
    assert.equal((await fetch(new URL(gridUrl(id, "bathymetry"), base))).status, 404);
});

test("bathymetry alone inherits each clock and fails closed on swapped bytes or changed manifest", async t => {
  const { events } = JSON.parse(await readFile(join(app, "..", bathymetryIndex), "utf8"));
  const local = await indexedGridFixture(t, pin => events.map(({ id }) =>
    ({ id, pairs: { bathymetry: gridMeta(id, "bathymetry", pin) } })), "bathymetry");
  for (const id of [gridEvent, scenarioId, otherScenario]) await local.stage(id, "bathymetry");
  assert.deepEqual(await local.advertised(), [
    { eventId: scenarioId, pair: "bathymetry", sha256: local.pin, independent: true },
    { eventId: gridEvent, pair: "bathymetry", sha256: local.pin },
  ]);
  const base = await local.listen();
  const get = path => fetch(new URL(path, base));
  assert.equal((await get("/@fs" + local.indexPath)).status, 403);
  assert.equal((await get(gridUrl(otherScenario, "bathymetry"))).status, 404);
  await local.stage(gridEvent, "bathymetry", Buffer.alloc(gridBytes));
  assert.equal((await get(gridUrl(gridEvent, "bathymetry"))).status, 404);
  await writeFile(local.indexPath, local.index + "\n");
  assert.equal((await get(gridUrl(scenarioId, "bathymetry"))).status, 404);
  assert.deepEqual(await local.advertised(), []);
});

test("coastal and component payloads cannot enter the standard comparison routes", async t => {
  const index = join(app, "../artifacts/eda/story/grid-alternatives-v1/index.json");
  const { events } = JSON.parse(await readFile(index, "utf8"));
  const config = await resolveConfig({ root: app, configFile: app + "vite.samples.config.ts", logLevel: "silent" }, "serve");
  const entries = JSON.parse(config.define?.__LOCAL_GRID_PAIRS__ ?? "[]").filter(e => ["coast", "component"].includes(e.alternative));
  const base = await start(t);
  const get = name => fetch(new URL("/__local-grid-alternatives/" + name, base));
  const expected = [];
  for (const { id, pairs, component_only } of events) {
    for (const [pair, meta] of Object.entries(pairs)) {
      assert.equal((await fetch(new URL(gridUrl(id, pair), base))).status, 404);
      const file = join(app, "../data/interim/grid-alternatives-v1/approved", meta.file);
      const response = await get(meta.file);
      if (!await access(file).then(() => true, () => false)) {
        assert.equal(response.status, 404);
        continue;
      }
      assert.equal(response.status, 200);
      assert.equal(digest(Buffer.from(await response.arrayBuffer())), meta.sha256);
      assert.equal((await fetch(new URL("/@fs" + file, base))).status, 403);
      expected.push({ eventId: id, pair, sha256: meta.sha256, independent: true,
        alternative: component_only ? "component" : "coast" });
    }
  }
  const order = (a,b) => (a.eventId + a.pair).localeCompare(b.eventId + b.pair);
  assert.deepEqual(entries.sort(order), expected.sort(order));
  assert.equal((await fetch(new URL("/@fs" + index, base))).status, 403);
  for (const name of ["usp0009j4n.coastal.bin", "usp0008rpa.product.bin", "usp0007jcu.fine.bin",
    "us10006jbi.product.bin", "usp0007jcu.product.bin?extra"])
    assert.equal((await get(name)).status, 404);
});

test("37 fine alternatives have independent file pins, retain clocks and cannot enter standard routes", async t => {
  const index = join(app, "../artifacts/eda/story/grid-review-v1/fine.json");
  const fine = JSON.parse(await readFile(index, "utf8"));
  const bathy = JSON.parse(await readFile(join(app, "..", bathymetryIndex), "utf8"));
  assert.deepEqual(Object.keys(fine), bathy.events.map(e => e.id));
  const config = await resolveConfig({ root: app, configFile: app + "vite.samples.config.ts", logLevel: "silent" }, "serve");
  const entries = JSON.parse(config.define?.__LOCAL_GRID_PAIRS__ ?? "[]").filter(e => e.alternative === "fine");
  const base = await start(t);
  const expected = [];
  for (const [eventId, meta] of Object.entries(fine)) {
    const name = eventId + ".fine.bin";
    const file = join(app, "../data/interim/fine-coverage-v1/first", name);
    const response = await fetch(new URL("/__local-grid-alternatives/" + name, base));
    assert.equal((await fetch(new URL(gridUrl(eventId, "fine"), base))).status, 404);
    if (!await access(file).then(() => true, () => false)) {
      assert.equal(response.status, 404);
      continue;
    }
    assert.equal(response.status, 200);
    assert.equal(digest(Buffer.from(await response.arrayBuffer())), meta.sha256);
    assert.equal((await fetch(new URL("/@fs" + file, base))).status, 403);
    expected.push({ eventId, pair: "fine", sha256: meta.sha256, alternative: "fine",
      ...([gridEvent, ...extraGridIds].includes(eventId) ? {} : { independent: true }) });
  }
  assert.deepEqual(entries, expected);
  assert.equal((await fetch(new URL("/@fs" + index, base))).status, 403);
});

test("four point-only maps require exact bytes and stay off standard routes", async t => {
  const path = "artifacts/eda/story/point-grids-v1/index.json";
  const index = JSON.parse(await readFile(join(app, "..", path), "utf8"));
  const base = await start(t);
  assert.deepEqual(Object.keys(index), ["official20010623203314130_33", "usp0008rpa", "usp000gs2d", "usp000h2g9"]);
  for (const [id, meta] of Object.entries(index)) {
    const name = id + ".point.bin";
    const file = join(app, "../data/interim/point-grids-v1/first", name);
    const url = new URL("/__local-grid-alternatives/" + name, base);
    assert.equal((await fetch(new URL(gridUrl(id, "point"), base))).status, 404);
    assert.equal((await fetch(new URL(gridUrl(id, "product"), base))).status, 404);
    const response = await fetch(url);
    if (await access(file).then(() => true, () => false)) {
      assert.equal(response.status, 200);
      assert.equal(digest(Buffer.from(await response.arrayBuffer())), meta.sha256);
      assert.equal((await fetch(new URL("/@fs" + file, base))).status, 403);
    } else assert.equal(response.status, 404);
  }
  assert.equal((await fetch(new URL("/@fs" + join(app, "..", path), base))).status, 403);
});

test("regional fields require pinned local data and cannot use travel-time routes", async t => {
  const index = "artifacts/eda/story/regional-wave-v1/index.json";
  const folder = "data/interim/regional-wave-v1/paired";
  const pins = JSON.parse(await readFile(join(app, "..", index), "utf8"));
  const root = await fixture(t);
  const file = id => join(root, folder, id + ".bin");
  const ids = Object.keys(pins);
  assert.deepEqual(ids, ["usp000fshy", "usp000jrsw", "usp000juhz"]);
  await mkdir(join(root, folder), { recursive: true });
  await mkdir(dirname(join(root, index)), { recursive: true });
  await copyFile(join(app, "..", index), join(root, index));
  const staged = [];
  for (const id of ids) {
    const source = join(app, "..", folder, id + ".bin");
    if (await access(source).then(() => true, () => false)) {
      await copyFile(source, file(id)); staged.push(id);
    }
  }
  const options = { root: join(root, "app"), configFile: app + "vite.samples.config.ts", logLevel: "silent" };
  const base = await start(t, options.root);
  const url = id => new URL("/__local-regional-waves/" + id + ".bin", base);
  for (const id of ids) {
    const response = await fetch(url(id));
    assert.equal(response.status, staged.includes(id) ? 200 : 404);
    if (response.ok) assert.equal(digest(Buffer.from(await response.arrayBuffer())), pins[id].sha256);
    assert.equal((await fetch(new URL(gridUrl(id, "product"),base))).status,404);
    assert.equal((await fetch(url(id) + "?extra")).status,404);
    assert.equal((await fetch(url(id),{method:"POST"})).status,404);
  }
  assert.equal((await fetch(url("usp0008rpa"))).status,404);
  for (const host of ["0.0.0.0","example.org"]) {
    const exposed = await resolveConfig({...options,server:{host}}, "serve");
    assert.equal(exposed.define?.__LOCAL_REGIONAL_WAVES__, undefined);
  }
  if (staged.length) {
    const id=staged[0], original=await readFile(file(id));
    assert.equal((await fetch(new URL("/@fs"+file(id),base))).status,403);
    const changed=Buffer.from(original); changed[10]^=1;
    await writeFile(file(id),changed);
    assert.equal((await fetch(url(id))).status,404);
    await writeFile(file(id),original);
    await writeFile(join(root,index),"{}");
    assert.equal((await fetch(url(id))).status,404);
  }
});
