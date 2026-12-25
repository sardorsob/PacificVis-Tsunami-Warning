// PLAYWRIGHT_MODULE=/absolute/path/to/playwright node app/scripts/check-grid-comparison.mjs http://127.0.0.1:4291
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";

const { cohort } = JSON.parse(readFileSync(new URL("../../artifacts/eda/story/grid-sensitivity-v1/index.json", import.meta.url), "utf8"));
assert.equal(cohort.length, 8);
assert.equal(new Set(cohort).size, 8, "Expected eight frozen event IDs.");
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
  const gridRequests = [], fineRequests = [];
  page.on("request", request => {
    const path = new URL(request.url()).pathname;
    if (path.startsWith("/__local-grid-alternatives/")) fineRequests.push(path);
    if (path.startsWith("/__local-grid-pairs/")) gridRequests.push(path);
  });

  await page.goto(new URL("/demos.html?view=explore&event=us10006jbi", base).href);
  const button = name => page.getByRole("button", { name, exact: true });
  const open = button("Compare grids");
  const panel = page.getByRole("region", { name: "Compare grid estimates" });
  const difference = page.getByRole("region", { name: "Travel-time difference key" });
  const event = page.getByRole("combobox", { name: "Event", exact: true });
  const snapshot = page.getByRole("slider", { name: "Snapshot time since earthquake" });
  const playback = page.getByRole("slider", { name: "Time since earthquake", exact: true });
  const map = page.locator("svg.story-map");
  const world = map.locator(":scope > g[transform]").first();
  const camera = () => world.getAttribute("transform");
  const historyState = () => page.evaluate(() => [location.href, history.length, window.gridCheckHistoryWrites]);
  const pairPaths = (id, kinds = ["scale", "product", "source", "bathymetry"]) => kinds.map(pair => `/__local-grid-pairs/${id}.${pair}.bin`);
  const checkNorth = async (id, frame) => {
    await button("Starting cell").click();
    await button("North start").click();
    await snapshot.waitFor();
    assert.equal(await snapshot.inputValue(), frame, `${id}: north changed the legacy snapshot step.`);
    assert.equal(await page.getByRole("slider", { name: "Independent snapshot elapsed time" }).count(), 0);
    assert.match(await panel.textContent(), /same elapsed zero/);
    assert.match(await panel.textContent(), /Not a corrected epicentre or a rupture model/);
    await button("Difference").click();
    await difference.getByText("North start earlier").waitFor();
    assert.equal(await snapshot.count(), 0);
    await button("Reference start").click();
    await snapshot.waitFor();
    assert.equal(await snapshot.inputValue(), frame);
  };
  const bathymetry = button("Bathymetry at 6′");
  const checkBathymetry = async (id, slider, frame) => {
    await bathymetry.click();
    assert(await panel.evaluate(el => el.scrollWidth <= el.clientWidth + 1), id + " comparison overflows");
    await button("ETOPO 6′").click();
    await slider.waitFor();
    assert.equal(await slider.inputValue(), frame, id);
    await button("GEBCO 6′").click();
    assert.equal(await slider.inputValue(), frame, id);
    await button("Difference").click();
    await difference.getByText("Absolute difference (minutes)").waitFor();
    assert.match(await difference.textContent(), /ETOPO2v2c 6′.*GEBCO 2025 6′/);
    assert.equal(await slider.count(), 0);
    await readout.locator("p").first().waitFor();
    const text = await readout.textContent();
    assert(text.startsWith("No estimates: ") || /ETOPO2v2c 6′.*GEBCO 2025 6′/.test(text), id);
    const count = fineRequests.length;
    await button("Fine grids 2′").click();
    await difference.getByText(/Filtered GEBCO 2025 2′/).waitFor();
    assert.equal(fineRequests.length, count + 1);
    assert.equal(fineRequests.at(-1), "/__local-grid-alternatives/" + id + ".fine.bin");
    assert.doesNotMatch(await panel.textContent(), /mixed 6′|Coastal 4′/);
    await button("GEBCO 2′").click();
    await slider.waitFor();
    assert.equal(await slider.inputValue(), frame);
    await button("ETOPO 2′").click();
    assert.equal(await slider.inputValue(), frame);
    await button("Difference").click();
    await difference.waitFor();
  };
  const selectEvent = async id => {
    await event.selectOption(id);
    // Tōhoku is the canonical default and omits the event query parameter.
    await page.waitForURL(url => (url.searchParams.get("event") ?? "official20110311054624120_30") === id);
    await event.waitFor();
    assert.equal(await event.inputValue(), id);
    assert.equal(await panel.count(), 0, `Grid comparison persisted onto ${id}.`);
  };

  await open.waitFor();
  if (await button("Play travel estimates").isVisible()) await button("Play travel estimates").click();
  await button("Pause travel estimates").waitFor();
  const entryCamera = await camera(), entryHistory = await historyState();
  assert(entryCamera, "Expected the rendered map camera.");
  await open.click();
  await snapshot.waitFor();
  assert.equal(await button("Resolution").getAttribute("aria-pressed"), "true");
  const entryFrame = await snapshot.inputValue();
  await button("ETOPO 6′").click();
  assert.equal(await snapshot.inputValue(), entryFrame, "Resolution toggle changed the snapshot step.");
  await button("Grid products").click();
  await snapshot.waitFor();
  await button("GEBCO 6′").click();
  assert.equal(await snapshot.inputValue(), entryFrame, "Product toggle changed the snapshot step.");
  await button("Difference").click();
  await difference.waitFor();
  assert.equal(await snapshot.count(), 0, "Difference unexpectedly shows a clock.");

  const readout = page.locator(".grid-readout-result");
  const entryReading = await readout.textContent(), beforePan = gridRequests.length;
  assert(entryReading?.trim(), "Expected a settled grid reading at entry.");
  assert.deepEqual(gridRequests, pairPaths("us10006jbi", ["scale", "product"]));
  await map.press("ArrowRight");
  await page.waitForFunction(before => {
    const text = document.querySelector(".grid-readout-result")?.textContent;
    return !!text?.trim() && text !== before;
  }, entryReading);
  assert.notEqual(await camera(), entryCamera, "Arrow pan did not change the camera.");
  assert.equal(gridRequests.length, beforePan, "Inspecting the map fetched another grid pair.");
  assert.deepEqual(await historyState(), entryHistory, "Grid inspection wrote browser history.");
  await checkNorth("us10006jbi", entryFrame);
  await checkBathymetry("us10006jbi", snapshot, entryFrame);
  assert.deepEqual(gridRequests, pairPaths("us10006jbi"));

  await button("Exit grids").click();
  await button("Play travel estimates").waitFor();
  await page.waitForFunction(() => document.activeElement?.textContent === "Compare grids");
  assert.equal(await panel.count(), 0);
  assert.equal(await camera(), entryCamera, "Exit did not restore the camera.");
  assert.equal(await playback.inputValue(), entryFrame, "Exit did not restore paused playback at the entry frame.");
  assert.deepEqual(await historyState(), entryHistory, "Exiting grid inspection wrote browser history.");

  await open.click();
  await snapshot.waitFor();
  await selectEvent("usp0007jcu");
  assert.equal(await open.count(), 0, "Grid comparison leaked onto an ineligible event.");
  await page.goBack();
  await open.waitFor();
  assert.equal(await panel.count(), 0, "Back restored an obsolete comparison session.");
  console.log("Gisborne grid comparison: matched step including north start, static difference, local lens readout, paused restoration, and event/history reset passed.");

  for (const id of cohort.filter(id => id !== "us10006jbi")) {
    await selectEvent(id);
    const before = gridRequests.length;
    const fox = id === "usp000j3mq";
    const pin = page.getByRole("combobox", { name: "Pinned reference B" });
    const pinLabel = page.locator("#story-b-location");
    const primaryLabel = page.locator(".story-lens-title__name");
    if (fox) {
      const beforeStation = page.url();
      await map.press("]");
      await page.waitForURL(url => url.href !== beforeStation && url.searchParams.has("at"));
      await page.locator(".story-lens-title__sub").getByText("Station location", { exact: true }).waitFor();
      await button("Add lens B").click();
    }
    await open.waitFor();
    const pins = async () => [await pin.inputValue(), (await pinLabel.textContent())?.split(". ")[0]];
    const entryPins = fox ? await pins() : null;
    const entryPrimary = fox ? await primaryLabel.textContent() : null;
    const entry = { camera: await camera(), history: await historyState() };
    if (fox) assert(entryPins.every(Boolean) && entryPrimary && entryPrimary !== entryPins[1],
      "Fox Islands must have two distinct station lenses.");

    await open.click();
    await snapshot.waitFor();
    assert.equal(await button("Resolution").getAttribute("aria-pressed"), "true");
    const frame = await snapshot.inputValue();
    for (const [pair, grid, label] of [
      ["Resolution", "ETOPO 6′", "Coarsened ETOPO2v2c 6′"],
      ["Grid products", "GEBCO 6′", "GEBCO 2025 6′"],
    ]) {
      await button(pair).click();
      await button(grid).click();
      await snapshot.waitFor();
      assert.equal(await snapshot.inputValue(), frame, `${id} ${pair} changed the snapshot step.`);
      await button("Difference").click();
      await difference.waitFor();
      assert.equal(await snapshot.count(), 0, `${id} ${pair} Difference kept the snapshot clock.`);
      await readout.locator("p").first().waitFor();
      const text = await readout.textContent();
      assert(text.startsWith("No estimates: ") || text.includes(label), `${id} ${pair} did not read the current pair.`);
      await button("ETOPO 2′").click();
    }
    await checkNorth(id, frame);
    await checkBathymetry(id, snapshot, frame);
    if (fox) {
      await map.press("ArrowRight");
      await readout.locator("p").first().waitFor();
      assert.notEqual(await camera(), entry.camera, "Fox Islands map did not pan.");
      assert.deepEqual(await pins(), entryPins, "Fox Islands pan changed pinned lens B.");
      assert.deepEqual(await historyState(), entry.history, "Fox Islands comparison wrote history.");
      await button("Exit grids").click();
      await open.waitFor();
      assert.equal(await camera(), entry.camera, "Fox Islands exit did not restore the camera.");
      assert.equal(await playback.inputValue(), frame, "Fox Islands exit did not restore the entry frame.");
      assert.equal(await primaryLabel.textContent(), entryPrimary, "Fox Islands exit lost primary lens A.");
      assert.deepEqual(await pins(), entryPins, "Fox Islands exit lost pinned lens B.");
      assert.deepEqual(await historyState(), entry.history, "Fox Islands exit wrote history.");
    }
    assert.deepEqual(gridRequests.slice(before), pairPaths(id), `${id} requested the wrong event or pairs.`);
    console.log(`${id}: four standard pairs and fine grids kept the entry step${fox ? "; station lenses restored on exit" : ""}.`);
  }
  const independent = page.getByRole("slider", { name: "Independent snapshot elapsed time" });
  const mixed = new Set(["usp0009j4n", "usp000bbpf", "official20100227063411530_30"]);
  const { events } = JSON.parse(readFileSync(new URL("../../artifacts/eda/story/grid-scenarios-v1/index.json", import.meta.url), "utf8"));
  assert.equal(events.length, 32);
  for (const { id } of events) {
    const before = gridRequests.length;
    await selectEvent(id);
    await open.waitFor();
    const published = page.getByRole("slider", { name: "Hours after the earthquake" });
    const scrub = id === "official20110311054624120_30";
    if (scrub) await published.fill("7.5");
    const initial = await historyState();
    await open.click();
    await difference.getByText("Absolute difference (minutes)").waitFor();
    const paused = await historyState();
    assert.equal(paused[1], initial[1], "A pause must not push history");
    if (scrub) assert.equal(new URL(paused[0]).searchParams.get("t"), "7.5");
    assert.match(await panel.textContent(), /Hypothetical point-source/);
    assert.equal(await button("Resolution").isDisabled(), mixed.has(id));
    assert.equal(await page.locator(".story-contour").count(), 0);
    if (!mixed.has(id)) {
      await button("Resolution").click();
      await difference.getByText(/coarsened ETOPO2v2c/).waitFor();
      await readout.locator("p").first().waitFor();
    }
    await button("Starting cell").click();
    await difference.getByText("North start earlier").waitFor();
    await readout.locator("p").first().waitFor();
    assert.equal(await independent.count(), 0);
    await button("North start").click();
    await independent.waitFor();
    assert.equal(await independent.inputValue(), "6");
    await button("Forward 10 minutes").click();
    await button("Reference start").click();
    assert.equal(await independent.inputValue(), "7");
    assert.equal(await bathymetry.isDisabled(), mixed.has(id));
    if (!mixed.has(id)) await checkBathymetry(id, independent, "7");
    await page.keyboard.press("Escape");
    await page.waitForFunction(() => document.activeElement?.textContent === "Compare grids");
    assert.equal(await panel.count(), 0);
    assert.deepEqual(await historyState(), paused, `${id}: inspection changed history`);
    if (scrub) {
      await page.reload();
      await published.waitFor();
      assert.equal(await published.inputValue(), "7.5");
    }
    const expected = mixed.has(id) ? ["product", "source"] : ["product", "scale", "source", "bathymetry"];
    assert.deepEqual(gridRequests.slice(before), expected.map(kind => `/__local-grid-pairs/${id}.${kind}.bin`));
    console.log(`${id}: independent comparisons and Escape passed.`);
  }
  assert.equal(new Set(fineRequests).size, 37);
  for (const [width, height] of [[320, 740], [390, 844], [844, 390]]) {
    await page.setViewportSize({ width, height });
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto(new URL("/demos.html?view=explore&event=us10006jbi", base).href);
    await open.click();
    await bathymetry.click();
    await snapshot.waitFor();
    await button("GEBCO 6′").click();
    await button("Difference").click();
    await difference.getByText("Absolute difference (minutes)").waitFor();
    assert(await panel.evaluate(el => el.scrollWidth <= el.clientWidth + 1), width + " comparison overflows");
    await button("Exit grids").click();
    await open.waitFor();
    console.log(width, height, "bathymetry controls passed with reduced motion.");
  }
} finally {
  await browser.close();
}
