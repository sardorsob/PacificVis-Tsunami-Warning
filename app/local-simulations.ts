import { createHash } from "node:crypto";
import { constants } from "node:fs";
import { open, readFile, realpath } from "node:fs/promises";
import { join } from "node:path";
import type { Plugin } from "vite";

const prefix = "/__local-simulations/";
// The reviewed pixel audit pin in scripts/story/assess_tsusy.py.
const pixelsPin = "7fd96d137463ed7d1a4fe4e9be393ac7648b9e9a4c97a99ea2c7c4756bd7cdc2";
const travelPixelsPin = "bfd5350c3f5093f274982141fb4997fbf40af42a49b0332475470b95923906fb";
const travelDirectory = "../data/interim/travel-time-v1/ten-minute";
const gridPrefix = "/__local-grid-pairs/";
const gridIndexPath = "../artifacts/eda/story/grid-sensitivity-v1/index.json";
const gridDirectory = "../data/interim/scale-v1/approved";
const gridEvent = "us10006jbi";
const gridByteLength = 1720 * 850 * 14;
// Set only to an independently reviewed UL04 index digest.
const gridIndexPin = "6d89e0eb3690ef4700fe3714fe64ef83b87ae552ad86d15f351b252806a2458e";

type GridEntry = { eventId: string; pair: "scale" | "product"; sha256: string };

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

async function checkedGridFile(path: string, pin: string, maxBytes: number, exact = false) {
  try {
    // Non-canonical paths include symlinks in either the filename or its ancestors.
    if (await realpath(path) !== path) return;
    const file = await open(path, constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK);
    try {
      const stat = await file.stat();
      const { size } = stat;
      if (!stat.isFile() || size > maxBytes || (exact && size !== maxBytes)) return;
      const bytes = await file.readFile();
      if (bytes.length === size && sha256(bytes) === pin) return bytes;
    } finally {
      await file.close();
    }
  } catch {
    // Local diagnostic files are optional; never fall back to unchecked bytes.
  }
}

async function checkedGridEntries(root: string): Promise<GridEntry[]> {
  const bytes = await checkedGridFile(join(root, gridIndexPath), gridIndexPin, 128 * 1024);
  if (!bytes) return [];
  const index = JSON.parse(bytes.toString("utf8"));
  if (index?.schema_version !== 1 || index.event?.id !== gridEvent
      || !Array.isArray(index.cohort) || !index.cohort.includes(gridEvent)
      || index.width !== 1720 || index.height !== 850
      || index.record?.stride_bytes !== 14 || index.record?.byte_order !== "little-endian") return [];
  const entries: GridEntry[] = [];
  for (const pair of ["scale", "product"] as const) {
    const meta = index.pairs?.[pair];
    if (meta?.file === `${gridEvent}.${pair}.bin` && meta.byte_length === gridByteLength
        && typeof meta.sha256 === "string" && /^[a-f0-9]{64}$/.test(meta.sha256))
      entries.push({ eventId: gridEvent, pair, sha256: meta.sha256 });
  }
  return entries;
}

function checkedGridPair(root: string, entry: GridEntry) {
  return checkedGridFile(join(root, gridDirectory, `${entry.eventId}.${entry.pair}.bin`),
    entry.sha256, gridByteLength, true);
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
      for (const entry of await checkedGridEntries(appRoot).catch(() => [])) {
        if (await checkedGridPair(appRoot, entry)) gridEntries.push(entry);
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
            const match = /^([a-z0-9_]+)\.(scale|product)\.bin$/.exec(url.slice(gridPrefix.length));
            if (match?.[1] === gridEvent) {
              const entries = await checkedGridEntries(config.root).catch(() => []);
              const entry = entries.find(entry => entry.pair === match[2]);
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
