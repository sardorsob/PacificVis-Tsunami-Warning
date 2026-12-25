// Run against a fully staged local samples server. Use --mobile for WebKit touch checks.
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const base = new URL(process.argv[2]);
assert.equal(base.protocol, "http:");
assert(["127.0.0.1", "localhost", "[::1]"].includes(base.hostname) && !base.username && !base.password);
const { chromium, webkit, devices } = createRequire(import.meta.url)(process.env.PLAYWRIGHT_MODULE ?? "playwright");
const mobile = process.argv.includes("--mobile");
const browser = await (mobile ? webkit : chromium).launch();
try {
  const page = await browser.newPage({ ...(mobile ? devices["iPhone 13"] : {}),
    viewport: mobile ? { width: 320, height: process.argv.includes("--compact") ? 451 : 568 } : { width: 1440, height: 900 }, reducedMotion: "reduce" });
  page.setDefaultTimeout(12000);
  const files = [], errors = [];
  await page.route(/^https?:/, route => new URL(route.request().url()).origin === base.origin ? route.continue() : route.abort());
  page.on("pageerror", e => errors.push(e.message));
  page.on("response", r => {
    const path = new URL(r.url()).pathname;
    if (path.startsWith("/__local-grid-alternatives/")) files.push([path.split("/").pop(), r.status()]);
  });
  const button = name => page.getByRole("button", { name, exact: true });
  const choose = name => mobile ? button(name).tap() : button(name).click();
  const panel = page.getByRole("region", { name: "Compare grid estimates" });
  const slider = page.getByRole("slider", { name: "Independent snapshot elapsed time" });
  const key = page.getByRole("region", { name: "Travel-time difference key" });
  for (const [id, clock, point] of [
    ["official20010623203314130_33","20:33:14.130 UTC","Distributed rupture omitted"],
    ["usp0008rpa","08:49:13.280 UTC","Delayed slump omitted"],
    ["usp000gs2d","19:43:50.650 UTC","First shock only"],
    ["usp000h2g9","22:03:14.470 UTC","stronger later shock"],
    ["official20100227063411530_30"], ["usp000bbpf"], ["usp0009j4n"],
    ["usp0007jcu", "04:03:35.480 UTC"], ["usp000h5np", "22:36:25.640 UTC"]]) {
    const before = files.length;
    await page.goto(new URL("/demos.html?view=explore&event=" + id, base).href);
    const trigger = point ? "Compare point grids" : clock ? "Compare component grids" : "Compare grids";
    await button(trigger).waitFor();
    const playback = page.locator('.story-clockbar input[type="range"]:enabled');
    await playback.waitFor();
    const frame = await playback.inputValue();
    assert.equal(files.length, before);
    await choose(trigger);
    await key.waitFor();
    if (point) {
      assert((await panel.textContent()).includes(clock));
      assert((await panel.textContent()).includes(point));
      if (mobile) {
        await page.waitForFunction(() => {
          const el = document.activeElement, box = el.getBoundingClientRect();
          return el.textContent === "Point source 2′" && box.height >= 44
            && box.top >= document.querySelector(".story-sheet__top").getBoundingClientRect().bottom
            && box.bottom <= innerHeight && document.documentElement.scrollWidth <= innerWidth;
        });
      }
      assert.equal(await button("Resolution").count(), 0);
      assert.equal(await button("Grid products").count(), 0);
    } else if (clock) {
      assert((await panel.textContent()).includes(clock));
      assert.match(await panel.textContent(), /Single component only/);
    } else {
      assert(await button("Resolution").isDisabled());
      assert(await button("Bathymetry at 6′").isDisabled());
      assert.equal(await button("Coastal 4′").isDisabled(), id === "usp0009j4n");
    }
    const options = point ? [["point","Point source 2′","GEBCO 2′"]] : clock ? [["product", "Grid products", "GEBCO 6′"], ["scale","Resolution","ETOPO 6′"],
      ["source","Starting cell","North start"], ["bathymetry","Bathymetry at 6′","GEBCO 6′"]]
      : [["coastal","Coastal 4′","ETOPO 4′"], ["fine","Fine grids 2′","GEBCO 2′"]].slice(id === "usp0009j4n" ? 1 : 0);
    for (const [kind, name, alternate] of options) {
      await choose(name);
      await choose(alternate);
      await slider.waitFor();
      assert.equal(await slider.inputValue(), "6");
      await choose("Difference");
      await key.waitFor();
      assert.deepEqual(files.at(-1), [id + "." + kind + ".bin", 200]);
      if (kind === "fine") assert.match(await key.textContent(), /GEBCO 2025 2′/);
      if (kind === "coastal") assert.match(await key.textContent(), /ETOPO2v2c 4′/);
      assert(await panel.evaluate(e => e.scrollWidth <= e.clientWidth + 1));
    }
    await page.keyboard.press("Escape");
    await page.waitForFunction(label => document.activeElement.textContent === label, trigger);
    assert.equal(await playback.inputValue(), frame);
    assert.equal(files.length - before, options.length);
    console.log(id, options.length, "alternatives and original clock passed");
  }
  assert.equal(files.length, 17);
  assert.deepEqual(errors, []);
} finally {
  await browser.close();
}
