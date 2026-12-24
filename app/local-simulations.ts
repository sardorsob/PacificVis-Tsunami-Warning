import { createHash } from "node:crypto";
import { constants } from "node:fs";
import { open, readFile, realpath } from "node:fs/promises";
import type { FileHandle } from "node:fs/promises";
import { join } from "node:path";
import type { Plugin } from "vite";

const prefix = "/__local-simulations/";
// The reviewed pixel audit pin in scripts/story/assess_tsusy.py.
const pixelsPin = "7fd96d137463ed7d1a4fe4e9be393ac7648b9e9a4c97a99ea2c7c4756bd7cdc2";
const travelPixelsPin = "bfd5350c3f5093f274982141fb4997fbf40af42a49b0332475470b95923906fb";
const travelDirectory = "../data/interim/travel-time-v1/ten-minute";
const gridPrefix = "/__local-grid-pairs/";
const gridIndexDirectory = "../artifacts/eda/story/grid-sensitivity-v1";
const scenarioIndexDirectory = "../artifacts/eda/story/grid-scenarios-v1";
const bathymetryIndexDirectory = "../artifacts/eda/story/grid-bathymetry-v1";
const bathymetryIndexPin = "005e43dddbb00921b1a770ffecc4801b87f8c164d30df45e49248dff875c4017";
const northIndexDirectory = "../artifacts/eda/story/grid-north-v1";
// Independently checked D-037 estimates, separate from both animation clocks.
const scenarioIndexPin = "f049b3262a896367574da4620794d9e2a5d8a66f3daa1056ca5140fa753c486a";
// North-only D-037 extension keeps the legacy D-036 playback clock.
const northIndexPin = "0ef7edbef9ea5e621a3d604031b8f8e474015ea0277eac77eb61020dd132d086";
const gridDirectory = "../data/interim/scale-v1/approved";
const pilotGridEvent = "us10006jbi";
const gridByteLength = 1720 * 850 * 14;
// Each event's index is independently reviewed; missing indices stay unavailable.
const gridIndexPins = new Map([
  [pilotGridEvent, "6d89e0eb3690ef4700fe3714fe64ef83b87ae552ad86d15f351b252806a2458e"],
  ["usp0008mdk", "9d4c84d9c49f123340b390db39213ef92a0696318269b48980ad34a9297fafec"],
  ["usp000d3ka", "4c13ade4c2866a3473509a126421c6bf018fb3533de82721300d4594c2dd7476"],
  ["usp000d3mb", "40a98638341a5ef45a694ca228a706004e2662cccaa12e6bc5c8efc919fdcc00"],
  ["usp000dt25", "1ac182801964c0b3b6fc93cad48858f212202f06b9b8f66af311350901d2b344"],
  ["usp000j3mq", "ca4ce0e1ca9dc0a87765d3ebae359ca10a6c10e67557094bca8fd6f88d1b2054"],
  ["usp000jeag", "f47c72c14f1495d9e2e76f39eae5e734b7d9f0715c0f3ff38ce2326948c2afab"],
  ["usc000f40j", "c9147a6f332ad8f2e3830c3700c7f3a55c4f5c22f433e6b671e8d5ae5d196484"],
]);

type GridEntry = { eventId: string; pair: "scale" | "product" | "source" | "bathymetry"; sha256: string; independent?: true };

function sha256(bytes: Buffer) {
  return createHash("sha256").update(bytes).digest("hex");
}

function loopbackHost(host: string | boolean | undefined) {
  return host === "localhost" || host === "127.0.0.1" || host === "::1";
}

async function checkedPixels(root: string, travel = false) {
  const audit = travel ? "travel-time-v1" : "tsusy-validation-v1";
  const pixels = await readFile(join(root, "../artifacts/eda/story", audit, "pixels.csv"))
    .catch(() => undefined);
  if (!pixels) return;
  if (sha256(pixels) !== (travel ? travelPixelsPin : pixelsPin)) return;
  const pins = new Map<string, string>();
  for (const row of pixels.toString("utf8").trimEnd().split("\n").slice(1)) {
    // Only the leading fields of either pinned audit are needed.
    const [event, travelPin, , , name, simulationPin] = row.split(",", 6);
    const pin = travel ? travelPin : simulationPin;
    if (!/^[a-z0-9_]+$/.test(event) || (!travel && name !== `${event}.png`) || !/^[a-f0-9]{64}$/.test(pin)
        || pins.has(event)) return;
    pins.set(event, pin);
  }
  return pins;
}

async function checkedPng(root: string, directory: string, event: string, pin: string) {
  const bytes = await readFile(join(root, directory, `${event}.png`)).catch(() => undefined);
  if (bytes && sha256(bytes) === pin) return bytes;
}

async function checkedSimulation(root: string, event: string) {
  const pin = (await checkedPixels(root))?.get(event);
  if (pin) return checkedPng(root, "../data/interim/tsusy-player", event, pin);
  const travelPin = (await checkedPixels(root, true))?.get(event);
  if (travelPin) return checkedPng(root, travelDirectory, event, travelPin);
}

async function withGridFile<T>(path: string, maxBytes: number, exact: boolean,
    check: (file: FileHandle, size: number) => Promise<T | undefined>) {
  try {
    // Non-canonical paths include symlinks in either the filename or its ancestors.
    if (await realpath(path) !== path) return;
    const file = await open(path, constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK);
    try {
      const stat = await file.stat();
      const { size } = stat;
      if (!stat.isFile() || size > maxBytes || (exact && size !== maxBytes)) return;
      return await check(file, size);
    } finally {
      await file.close();
    }
  } catch {
    // Local diagnostic files are optional; never fall back to unchecked bytes.
  }
}

function checkedGridFile(path: string, pin: string, maxBytes: number, exact = false) {
  return withGridFile(path, maxBytes, exact, async (file, size) => {
    const bytes = await file.readFile();
    if (bytes.length === size && sha256(bytes) === pin) return bytes;
  });
}

function checkedPairPin(meta: unknown, eventId: string, pair: GridEntry["pair"]) {
  if (isRecord(meta) && meta.file === `${eventId}.${pair}.bin` && meta.byte_length === gridByteLength
      && typeof meta.sha256 === "string" && /^[a-f0-9]{64}$/.test(meta.sha256)) return meta.sha256;
}

async function checkedLegacyEntries(root: string, eventId: string): Promise<GridEntry[]> {
  const pin = gridIndexPins.get(eventId);
  if (!pin) return [];
  const indexFile = join(root, gridIndexDirectory, eventId === pilotGridEvent ? "" : eventId, "index.json");
  const bytes = await checkedGridFile(indexFile, pin, 128 * 1024);
  if (!bytes) return [];
  const index = JSON.parse(bytes.toString("utf8"));
  if (index?.schema_version !== 1 || index.event?.id !== eventId
      || !Array.isArray(index.cohort) || !index.cohort.includes(eventId)
      || index.width !== 1720 || index.height !== 850
      || index.record?.stride_bytes !== 14 || index.record?.byte_order !== "little-endian") return [];
  const entries: GridEntry[] = [];
  for (const pair of ["scale", "product"] as const) {
    const sha256 = checkedPairPin(index.pairs?.[pair], eventId, pair);
    if (sha256) entries.push({ eventId, pair, sha256 });
  }
  return entries;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

async function checkedExtensionEntries(root: string, pair: "source" | "bathymetry"): Promise<GridEntry[]> {
  const north = pair === "source";
  const indexFile = join(root, north ? northIndexDirectory : bathymetryIndexDirectory, "index.json");
  const bytes = await checkedGridFile(indexFile, north ? northIndexPin : bathymetryIndexPin, 128 * 1024);
  if (!bytes) return [];
  const index: unknown = JSON.parse(bytes.toString("utf8"));
  if (!isRecord(index) || index.schema_version !== 1 || index.width !== 1720 || index.height !== 850
      || index.stride_bytes !== 14 || index.byte_order !== "little-endian"
      || !Array.isArray(index.events) || index.events.length !== (north ? gridIndexPins.size : 37)) return [];
  const entries: GridEntry[] = [];
  let previous = "";
  for (const event of index.events) {
    if (!isRecord(event) || typeof event.id !== "string" || !/^[a-z0-9_]+$/.test(event.id)
        || (north && !gridIndexPins.has(event.id))
        || event.id <= previous || !isRecord(event.pairs) || Object.keys(event.pairs).length !== 1)
      return [];
    const sha256 = checkedPairPin(event.pairs[pair], event.id, pair);
    if (!sha256) return [];
    // Inherit the event's existing clock even if only this payload is staged.
    entries.push({ eventId: event.id, pair, sha256,
      ...(gridIndexPins.has(event.id) ? {} : { independent: true }) });
    previous = event.id;
  }
  return entries;
}

async function checkedScenarioEntries(root: string): Promise<GridEntry[]> {
  const indexFile = join(root, scenarioIndexDirectory, "index.json");
  const bytes = await checkedGridFile(indexFile, scenarioIndexPin, 128 * 1024);
  if (!bytes) return [];
  const index: unknown = JSON.parse(bytes.toString("utf8"));
  if (!isRecord(index) || index.schema_version !== 1 || index.width !== 1720 || index.height !== 850
      || index.stride_bytes !== 14 || !Array.isArray(index.events)) return [];
  const ids = new Set<string>();
  const entries: GridEntry[] = [];
  for (const event of index.events) {
    if (!isRecord(event) || typeof event.id !== "string" || !/^[a-z0-9_]+$/.test(event.id)
        || gridIndexPins.has(event.id) || ids.has(event.id) || !isRecord(event.pairs)
        || !Object.hasOwn(event.pairs, "product")) return [];
    const { id, pairs } = event;
    ids.add(id);
    for (const [pair, meta] of Object.entries(pairs)) {
      if (pair !== "scale" && pair !== "product" && pair !== "source") return [];
      const sha256 = checkedPairPin(meta, id, pair);
      if (!sha256) return [];
      entries.push({ eventId: id, pair, sha256, independent: true });
    }
  }
  return entries;
}

function gridPairPath(root: string, entry: GridEntry) {
  return join(root, gridDirectory, `${entry.eventId}.${entry.pair}.bin`);
}

function checkedGridPair(root: string, entry: GridEntry) {
  return checkedGridFile(gridPairPath(root, entry), entry.sha256, gridByteLength, true);
}

function isStagedGridPair(root: string, entry: GridEntry, chunk: Buffer) {
  return withGridFile(gridPairPath(root, entry), gridByteLength, true, async (file, size) => {
    const hash = createHash("sha256");
    for (let offset = 0; offset < size;) {
      const { bytesRead } = await file.read(chunk, 0, Math.min(chunk.length, size - offset), offset);
      if (!bytesRead) return false;
      hash.update(chunk.subarray(0, bytesRead));
      offset += bytesRead;
    }
    return (await file.stat()).size === size && hash.digest("hex") === entry.sha256;
  });
}

export function localSimulations(): Plugin {
  return {
    name: "checked-local-simulations",
    apply: (_config, { command, isPreview }) => command === "serve" && !isPreview,
    async config({ root, server }) {
      if (!loopbackHost(server?.host)) return;
      const appRoot = root ?? process.cwd();
      const [pins, travelPins] = await Promise.all([checkedPixels(appRoot), checkedPixels(appRoot, true)]);
      const define: Record<string, string> = {};
      if (pins) define.__LOCAL_SIMULATION_IDS__ = JSON.stringify([...pins.keys()]);
      if (travelPins) {
        const verified = await Promise.all([...travelPins].map(async ([id, pin]) =>
          !pins?.has(id) && await checkedPng(appRoot, travelDirectory, id, pin) ? id : undefined));
        const ids = verified.filter(id => id !== undefined);
        if (ids.length) define.__LOCAL_TRAVEL_IDS__ = JSON.stringify(ids);
      }
      const gridEntries: GridEntry[] = [];
      const candidates: GridEntry[] = [];
      for (const eventId of gridIndexPins.keys()) {
        candidates.push(...await checkedLegacyEntries(appRoot, eventId).catch(() => []));
      }
      candidates.push(...await checkedExtensionEntries(appRoot, "source").catch(() => []));
      candidates.push(...await checkedScenarioEntries(appRoot).catch(() => []));
      candidates.push(...await checkedExtensionEntries(appRoot, "bathymetry").catch(() => []));
      const chunk = Buffer.allocUnsafe(256 * 1024);
      for (const entry of candidates) {
        if (await isStagedGridPair(appRoot, entry, chunk)) gridEntries.push(entry);
      }
      if (gridEntries.length) define.__LOCAL_GRID_PAIRS__ = JSON.stringify(gridEntries);
      return { define };
    },
    configureServer({ middlewares, config }) {
      middlewares.use(async (req, res, next) => {
        const url = req.url ?? "";
        const grid = url.startsWith(gridPrefix);
        if (!grid && !url.startsWith(prefix)) return next();
        res.setHeader("Cache-Control", "no-store");
        res.setHeader("Cross-Origin-Resource-Policy", "same-origin");
        const loopback = ["127.0.0.1", "::1", "::ffff:127.0.0.1"];
        if (req.method === "GET" && loopbackHost(config.server.host)
            && /^(?:localhost|127\.0\.0\.1|\[::1\])(?::[0-9]{1,5})?$/i.test(req.headers.host ?? "")
            && loopback.includes(req.socket.localAddress ?? "")
            && loopback.includes(req.socket.remoteAddress ?? "")) {
          let bytes: Buffer | undefined;
          if (grid) {
            const match = /^([a-z0-9_]+)\.(scale|product|source|bathymetry)\.bin$/.exec(url.slice(gridPrefix.length));
            if (match) {
              const [, eventId, pair] = match;
              const extensions = pair === "bathymetry" || (pair === "source" && gridIndexPins.has(eventId));
              const entries = await (extensions ? checkedExtensionEntries(config.root, pair)
                : gridIndexPins.has(eventId) ? checkedLegacyEntries(config.root, eventId)
                : checkedScenarioEntries(config.root)).catch(() => []);
              const entry = entries.find(entry => entry.eventId === eventId && entry.pair === pair);
              if (entry) bytes = await checkedGridPair(config.root, entry);
            }
          } else {
            const match = /^([a-z0-9_]+)\.png$/.exec(url.slice(prefix.length));
            if (match) bytes = await checkedSimulation(config.root, match[1]).catch(() => undefined);
          }
          if (bytes) {
            res.writeHead(200, { "Content-Type": grid ? "application/octet-stream" : "image/png",
              "Content-Length": bytes.length });
            return res.end(bytes);
          }
        }
        res.writeHead(404).end();
      });
    },
  };
}
