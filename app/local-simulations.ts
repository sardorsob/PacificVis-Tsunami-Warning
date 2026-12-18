import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import type { Plugin } from "vite";

const prefix = "/__local-simulations/";
// The reviewed pixel audit pin in scripts/story/assess_tsusy.py.
const pixelsPin = "7fd96d137463ed7d1a4fe4e9be393ac7648b9e9a4c97a99ea2c7c4756bd7cdc2";

function sha256(bytes: Buffer) {
  return createHash("sha256").update(bytes).digest("hex");
}

function loopbackHost(host: string | boolean | undefined) {
  return host === "localhost" || host === "127.0.0.1" || host === "::1";
}

async function checkedPixels(root: string) {
  const pixels = await readFile(join(root, "../artifacts/eda/story/tsusy-validation-v1/pixels.csv"))
    .catch(() => undefined);
  if (!pixels) return;
  if (sha256(pixels) !== pixelsPin) return;
  const pins = new Map<string, string>();
  for (const row of pixels.toString("utf8").trimEnd().split("\n").slice(1)) {
    // The first six fields of the pinned audit are unquoted; later fields may contain commas.
    const [event, , , , name, pin] = row.split(",", 6);
    if (!/^[a-z0-9_]+$/.test(event) || name !== `${event}.png` || !/^[a-f0-9]{64}$/.test(pin)
        || pins.has(event)) return;
    pins.set(event, pin);
  }
  return pins;
}

async function checkedSimulation(root: string, event: string) {
  const pin = (await checkedPixels(root))?.get(event);
  if (!pin) return;
  const bytes = await readFile(join(root, "../data/interim/tsusy-player", `${event}.png`));
  if (sha256(bytes) === pin) return bytes;
}

export function localSimulations(): Plugin {
  return {
    name: "checked-local-simulations",
    apply: (_config, { command, isPreview }) => command === "serve" && !isPreview,
    async config({ root, server }) {
      if (!loopbackHost(server?.host)) return;
      const pins = await checkedPixels(root ?? process.cwd());
      if (pins) return { define: { __LOCAL_SIMULATION_IDS__: JSON.stringify([...pins.keys()]) } };
    },
    configureServer({ middlewares, config }) {
      middlewares.use(async (req, res, next) => {
        if (!req.url?.startsWith(prefix)) return next();
        res.setHeader("Cache-Control", "no-store");
        res.setHeader("Cross-Origin-Resource-Policy", "same-origin");
        const match = /^([a-z0-9_]+)\.png$/.exec(req.url.slice(prefix.length));
        const loopback = ["127.0.0.1", "::1", "::ffff:127.0.0.1"];
        if (req.method === "GET" && match && loopbackHost(config.server.host)
            && /^(?:localhost|127\.0\.0\.1|\[::1\])(?::[0-9]{1,5})?$/i.test(req.headers.host ?? "")
            && loopback.includes(req.socket.localAddress ?? "")
            && loopback.includes(req.socket.remoteAddress ?? "")) {
          const bytes = await checkedSimulation(config.root, match[1]).catch(() => undefined);
          if (bytes) {
            res.writeHead(200, { "Content-Type": "image/png", "Content-Length": bytes.length });
            return res.end(bytes);
          }
        }
        res.writeHead(404).end();
      });
    },
  };
}
