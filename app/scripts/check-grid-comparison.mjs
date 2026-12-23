// PLAYWRIGHT_MODULE=/absolute/path/to/playwright node app/scripts/check-grid-comparison.mjs http://127.0.0.1:4291
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const base = new URL(process.argv[2] ?? "http://127.0.0.1:4291");
assert(base.protocol === "http:" && ["127.0.0.1", "[::1]", "localhost"].includes(base.hostname)
  && !base.username && !base.password, "Use a loopback Vite development server.");
const { chromium } = createRequire(import.meta.url)(process.env.PLAYWRIGHT_MODULE ?? "playwright");
const browser = await chromium.launch();

try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, reducedMotion: "no-preference" });
  page.setDefaultTimeout(15_000);
  await page.route(/^https?:/, route => new URL(route.request().url()).origin === base.origin ? route.continue() : route.abort());
  await page.addInitScript(() => {
    window.gridCheckHistoryWrites = 0;
    for (const method of ["pushState", "replaceState"]) {
      const original = history[method].bind(history);
      history[method] = (...args) => { window.gridCheckHistoryWrites++; return original(...args); };
    }
  });
  const gridRequests = [];
  page.on("request", request => {
    const path = new URL(request.url()).pathname;
    if (path.startsWith("/__local-grid-pairs/")) gridRequests.push(path);
  });

  await page.goto(new URL("/demos.html?view=explore&event=us10006jbi", base).href);
  const button = name => page.getByRole("button", { name, exact: true });
  const open = button("Compare grids");
  const panel = page.getByRole("region", { name: "Compare grid estimates" });
  const snapshot = page.getByRole("slider", { name: "Snapshot time since earthquake" });
  const playback = page.getByRole("slider", { name: "Time since earthquake", exact: true });
  const world = page.locator("svg.story-map > g[transform]").first();
  const camera = () => world.getAttribute("transform");
  const historyState = () => page.evaluate(() => [location.href, history.length, window.gridCheckHistoryWrites]);

  await open.waitFor();
  if (await button("Play travel estimates").isVisible()) await button("Play travel estimates").click();
  await button("Pause travel estimates").waitFor();
  const entryCamera = await camera(), entryHistory = await historyState();
  assert(entryCamera, "Expected the rendered map camera.");
  await open.click();
  await snapshot.waitFor();
  const entryFrame = await snapshot.inputValue();
  await button("ETOPO 6′").click();
  assert.equal(await snapshot.inputValue(), entryFrame, "Resolution toggle changed the snapshot step.");
  await button("Grid products").click();
  await snapshot.waitFor();
  await button("GEBCO 6′").click();
  assert.equal(await snapshot.inputValue(), entryFrame, "Product toggle changed the snapshot step.");
  await button("Difference").click();
  await page.getByRole("region", { name: "Travel-time difference key" }).waitFor();
  assert.equal(await snapshot.count(), 0, "Difference unexpectedly shows a clock.");

  const readout = page.locator(".grid-readout-result");
  const entryReading = await readout.textContent(), beforePan = gridRequests.length;
  assert(entryReading?.trim(), "Expected a settled grid reading at entry.");
  assert.deepEqual(gridRequests, ["scale", "product"].map(pair => `/__local-grid-pairs/us10006jbi.${pair}.bin`));
  await page.locator("svg.story-map").press("ArrowRight");
  await page.waitForFunction(before => {
    const text = document.querySelector(".grid-readout-result")?.textContent;
    return !!text?.trim() && text !== before;
  }, entryReading);
  assert.notEqual(await camera(), entryCamera, "Arrow pan did not change the camera.");
  assert.equal(gridRequests.length, beforePan, "Inspecting the map fetched another grid pair.");
  assert.deepEqual(await historyState(), entryHistory, "Grid inspection wrote browser history.");

  await button("Exit grids").click();
  await button("Play travel estimates").waitFor();
  await page.waitForFunction(() => document.activeElement?.textContent === "Compare grids");
  assert.equal(await panel.count(), 0);
  assert.equal(await camera(), entryCamera, "Exit did not restore the camera.");
  assert.equal(await playback.inputValue(), entryFrame, "Exit did not restore paused playback at the entry frame.");
  assert.deepEqual(await historyState(), entryHistory, "Exiting grid inspection wrote browser history.");

  await open.click();
  await snapshot.waitFor();
  await page.getByRole("combobox", { name: "Event", exact: true }).selectOption("us20003k7a");
  await page.waitForURL(url => url.searchParams.get("event") === "us20003k7a");
  await page.getByRole("combobox", { name: "Event", exact: true }).waitFor();
  assert.equal(await panel.count(), 0, "Grid comparison persisted onto another event.");
  await page.goBack();
  await open.waitFor();
  assert.equal(await panel.count(), 0, "Back restored an obsolete comparison session.");

  console.log("Gisborne grid comparison: matched step, static difference, local lens readout, paused restoration, and event/history reset passed.");
} finally {
  await browser.close();
}
