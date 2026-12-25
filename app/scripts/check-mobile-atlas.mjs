// PLAYWRIGHT_MODULE=/absolute/path/to/playwright node app/scripts/check-mobile-atlas.mjs http://127.0.0.1:4308
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const base = new URL(process.argv[2] ?? "http://127.0.0.1:4308");
assert(base.protocol === "http:" && ["127.0.0.1", "[::1]", "localhost"].includes(base.hostname)
  && !base.username && !base.password, "Use the loopback samples server with local animations.");
const { webkit, devices } = createRequire(import.meta.url)(process.env.PLAYWRIGHT_MODULE ?? "playwright");
const browser = await webkit.launch();
try {
  const page = await browser.newPage({ ...devices["iPhone 13"], viewport: { width: 320, height: 568 }, reducedMotion: "reduce" });
  page.setDefaultTimeout(10000);
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.route(/^https?:/, route => new URL(route.request().url()).origin === base.origin ? route.continue() : route.abort());
  const button = name => page.getByRole("button", { name, exact: true });
  const picker = name => page.getByRole("combobox", { name, exact: true });
  const focusOnHeading = () => page.waitForFunction(() => document.activeElement.matches("main h1.story-title"));
  const slider = page.getByRole("slider");
  await page.goto(new URL("/demos.html?view=events", base).href);
  await page.locator(".events-row").filter({ hasText: "Maule," }).press("Enter");
  await picker("Station A").waitFor();
  await focusOnHeading();
  await picker("Station A").selectOption("9414290");
  await button("Add lens B").tap();
  await page.locator(".story-b-caption").waitFor();
  for (const [width, height] of [[320, 451], [320, 568], [390, 664], [390, 844], [844, 390]]) {
    await page.setViewportSize({ width, height });
    await page.waitForFunction(() => {
      const box = selector => document.querySelector(selector)?.getBoundingClientRect();
      const title = box(".story-lens-title"), caption = box(".story-b-caption"), sheet = box(".story-sheet");
      return box(".story-map").width === innerWidth && box(".story-map").height === innerHeight
        && title?.top >= 0 && title.right <= innerWidth && caption?.bottom <= innerHeight
        && (caption.right <= sheet.left || caption.bottom <= sheet.top - 7)
        && document.documentElement.scrollWidth <= innerWidth;
    });
    for (const name of ["Event", "Station A", "Pinned reference B"]) {
      assert((await picker(name).boundingBox()).height >= 44, name + " touch height");
    }
  }
  await page.setViewportSize({ width: 320, height: 568 });
  await picker("Event").focus();
  for (let i = 0; i < 12 && !await picker("Pinned reference B").evaluate(el => el === document.activeElement); i++) {
    await page.keyboard.press("Tab");
  }
  await page.waitForFunction(() => {
    const el = document.activeElement, box = el.getBoundingClientRect();
    return el.getAttribute("aria-label") === "Pinned reference B"
      && box.top >= document.querySelector(".story-sheet__top").getBoundingClientRect().bottom && box.bottom <= innerHeight;
  });
  await button("Compare").tap();
  await button("Reported times").tap();
  for (const direction of ["goBack", "goForward"]) {
    await page[direction]();
    await page.getByRole("heading", { name: direction === "goBack" ? "Compare records" : "Reported times", exact: true }).waitFor();
    await focusOnHeading();
  }
  await button("All events").press("Enter");
  await page.locator(".events-row").first().waitFor();
  await focusOnHeading();
  for (const [id, view] of [["us10006jbi", "Compare"], ["usp0007jcu", "Reported times"]]) {
    await picker("Event").selectOption(id);
    await page.waitForFunction(() => document.querySelector('input[type="range"]:enabled')?.value === "0");
    await slider.press("ArrowRight");
    assert.equal(await slider.inputValue(), "1");
    await button(view).tap();
    await button("Map").tap();
    await page.waitForFunction(() => document.querySelector('input[type="range"]:enabled')?.value === "1");
  }
  await picker("Event").selectOption("usp000j3mq");
  await button("Compare grids").waitFor();
  await slider.fill("7");
  if (await button("Add lens B").count()) await button("Add lens B").tap();
  for (const [width, height] of [[320, 451], [320, 568], [390, 844], [844, 390]]) {
    await page.setViewportSize({ width, height });
    await button("Compare grids").tap();
    const fine = button("Fine grids 2′");
    await fine.focus();
    await page.waitForFunction(() => {
      const el = document.activeElement, box = el.getBoundingClientRect();
      return el.textContent === "Fine grids 2′" && box.height >= 44
        && box.top >= document.querySelector(".story-sheet__top").getBoundingClientRect().bottom
        && box.bottom <= innerHeight && document.documentElement.scrollWidth <= innerWidth;
    });
    await fine.tap();
    await button("GEBCO 2′").tap();
    await slider.waitFor();
    assert.equal(await slider.inputValue(), "7");
    await button("Difference").tap();
    await page.getByText(/Filtered GEBCO 2025 2′/).first().waitFor();
    await page.keyboard.press("Escape");
    await page.waitForFunction(() => document.activeElement.textContent === "Compare grids");
    assert.equal(await slider.inputValue(), "7");
    await page.locator(".story-b-caption").waitFor();
  }
  assert.deepEqual(errors, []);
  console.log("Mobile WebKit passed navigation, focus, lens placement, picker size and paused frame checks.");
} finally {
  await browser.close();
}
