// PLAYWRIGHT_MODULE=/absolute/path/to/playwright node app/scripts/check-event-playback.mjs http://127.0.0.1:4291
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const base = new URL(process.argv[2] ?? "http://127.0.0.1:4291");
assert(base.protocol === "http:" && ["127.0.0.1", "[::1]", "localhost"].includes(base.hostname)
  && !base.username && !base.password, "Use a loopback samples server with the local animation files.");
const { chromium } = createRequire(import.meta.url)(process.env.PLAYWRIGHT_MODULE ?? "playwright");
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1360, height: 840 }, reducedMotion: "no-preference" });
  page.setDefaultTimeout(12_000);
  await page.route(/^https?:/, route => new URL(route.request().url()).origin === base.origin ? route.continue() : route.abort());
  // A browser can withhold or vary canvas readback. The atlas must read numerical thresholds from the file.
  await page.addInitScript(() => {
    CanvasRenderingContext2D.prototype.getImageData = () => { throw new Error("Canvas readback unavailable"); };
  });
  const errors = [], files = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("response", response => {
    if (new URL(response.url()).pathname.startsWith("/__local-simulations/"))
      files.push([new URL(response.url()).pathname, response.status()]);
  });
  await page.goto(new URL("/demos.html?view=events", base).href);
  const picker = page.getByRole("combobox", { name: "Event", exact: true });
  const options = await picker.evaluate(select => Array.from(select.options, o => ({ id: o.value, label: o.text })));
  assert.equal(new Set(options.map(o => o.id)).size, 49);
  assert.equal(files.length, 0);
  const first = options.find(o => o.label.startsWith("Fox Islands,"));
  assert(first);
  const bar = page.locator(".story-clockbar");
  const frame = page.locator('#story-world image[href^="blob:"]');
  for (const event of [first, ...options.filter(o => o !== first)]) {
    try {
      if (event === first) await page.locator(".events-row").filter({ hasText: "Fox Islands," }).click();
      else await picker.selectOption(event.id);
      await bar.locator('button[aria-label^="Pause"], [role="alert"]').first().waitFor();
      assert.equal(await bar.getByRole("alert").count(), 0, "Playback failed");
      assert.equal(await picker.inputValue(), event.id);
      await page.locator("#events-land").waitFor({ state: "attached" });
      await page.waitForFunction(() => document.querySelector('.story-clockbar input[type="range"]')?.valueAsNumber > 0);
      if (event.label.endsWith("NOAA contours")) {
        assert(await page.locator("#story-world .story-contour").count() > 0);
        assert.equal(await frame.count(), 0);
      } else {
        assert.deepEqual(files.at(-1), [`/__local-simulations/${event.id}.png`, 200]);
        const before = await frame.getAttribute("href");
        await page.waitForFunction(url => {
          const after = document.querySelector('#story-world image[href^="blob:"]')?.getAttribute("href");
          return after && after !== url;
        }, before);
      }
    } catch (error) {
      throw new Error(`${event.label} (${event.id}): ${error.message}`, { cause: error });
    }
  }
  assert.equal(files.length, 41);
  assert.deepEqual(errors, []);
  console.log(base.origin, "49 direct selections advanced with detailed land, including 41 raster animations.");
} finally {
  await browser.close();
}
