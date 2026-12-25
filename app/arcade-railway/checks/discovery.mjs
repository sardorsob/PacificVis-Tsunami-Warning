// Run against the local static preview, once for each supported browser.
import { createRequire } from "node:module";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { eventPath, mapPath } from "../app/src/demos/catalog.js";

const { events } = JSON.parse(readFileSync(new URL("../../atlas/screened.json", import.meta.url)));
const pw = createRequire(import.meta.url)(process.env.PLAYWRIGHT_MODULE ?? "playwright");
const mobile = process.argv.includes("--mobile");
const base = "http://127.0.0.1:4173";
const browser = await (mobile ? pw.webkit : pw.chromium).launch();
const errors = [];
try {
  const page = await browser.newPage({
    ...(mobile ? pw.devices["iPhone 13"] : {}),
    viewport: mobile ? {width:320,height:568} : {width:1366,height:768},
    deviceScaleFactor:1, reducedMotion:"reduce",
  });
  page.setDefaultTimeout(6000);
  page.on("pageerror", err => errors.push(err.message));
  await page.route("**/*", route => route.request().url().startsWith(base + "/") ? route.continue() : route.abort());
  const q = selector => page.locator(selector);
  const button = name => page.getByRole("button", {name, exact:true});
  const hit = node => mobile ? node.tap() : node.click();
  const snap = async name => {
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth &&
      [...document.querySelectorAll("dialog[open]")].every(d => d.scrollWidth <= d.clientWidth)), name);
    if (process.env.SHOTS) await page.screenshot({path:process.env.SHOTS + "/" + name + (mobile?"m":"d") + ".png"});
  };

  await page.goto(base);
  await button("Search").waitFor();
  assert.match(await page.title(), /Tsunami Propagation Explorer/);
  await page.getByRole("link", {name:/GitHub/}).waitFor();
  await snap("overview");
  const labels = await page.getByRole("combobox", {name:"Event",exact:true}).locator("option").allTextContents();
  assert.equal(new Set(labels).size, events.length);
  assert.deepEqual(labels.filter(s => s.includes("Shingū")).map(s => s.match(/\d\d:\d\d UTC/)?.[0]), ["10:07 UTC","14:57 UTC"]);
  const open = async () => {
    await hit(button("Search"));
    await q("dialog[open] input[type=search]").waitFor();
  };
  await open();
  const field = page.getByRole("searchbox");
  const matches = q(".find-map");
  assert(await field.evaluate(el => document.activeElement === el));
  assert.equal(await matches.count(),events.length);
  for (const [term, count] of [["Japan tsunami 2011",1],["Tohoku",1],["2010 chile",1],["Aitape",2],
    ["Kirakira",4],["usp000bbpf",1],["Shingu 2004",2]]) {
    await field.fill(term);
    assert.equal(await matches.count(), count, term);
  }
  assert.match(await matches.nth(0).textContent(), /10:07 UTC/);
  assert.match(await matches.nth(1).textContent(), /14:57 UTC/);
  await snap("search");
  if (!mobile) {
    await field.press("ArrowDown");
    assert(await matches.first().evaluate(el => el === document.activeElement));
    await page.keyboard.press("ArrowDown");
    assert(await matches.last().evaluate(el => el === document.activeElement));
  }
  await hit(button("Clear"));
  const family = page.getByRole("combobox", {name:"Map type", exact:true});
  const comparison = page.getByRole("combobox", {name:"Grid comparison", exact:true});
  await family.selectOption("depth");
  assert.equal(await matches.count(),9);
  await comparison.selectOption("fine");
  assert.equal(await matches.count(),0);
  await page.getByText(/No matches/).waitFor();
  await hit(button("Clear"));
  await page.keyboard.press("Escape");
  await q("dialog[open]").waitFor({state:"detached"});
  if (!mobile) assert(await button("Search").evaluate(el => el === document.activeElement));
  await open();
  await field.fill("Aitape 2002");
  await field.press("Enter");
  await q(".story-grid-trigger").waitFor();
  assert.equal(new URL(page.url()).searchParams.get("event"), "usp000bbpf");
  await page.goto(base + "/events/");
  await field.waitFor();
  await field.fill("Tohoku");
  assert.equal(await q(".directory li:visible").count(),1);
  await snap("directory");
  const firstResult = q(".directory li:visible strong").first();
  const rect = await firstResult.boundingBox();
  assert(rect && rect.y + rect.height <= page.viewportSize().height, "First result should be visible");
  await hit(q(".directory li:visible a").first());
  const tohoku = events.find(e => e.label.startsWith("Tōhoku"));
  await page.waitForURL(base + eventPath(tohoku));
  await snap("details");
  await hit(q(".action"));
  await q(".story-grid-trigger").waitFor();
  await hit(button("Share"));
  assert.equal(await page.getByLabel("Event link", {exact:true}).inputValue(), base + mapPath(tohoku.id));
  assert.equal(await page.getByRole("link", {name:"Local MCP setup"}).getAttribute("href"), "/mcp/");
  await hit(page.getByRole("link", {name:"Event details and comparisons"}));
  await page.waitForURL(base + eventPath(tohoku));
  const shocks = events.filter(e => e.label.startsWith("Shingū"));
  await page.goto(base + eventPath(shocks[0]));
  await hit(q('main a[href="' + eventPath(shocks[1]) + '"]'));
  await page.waitForURL(base + eventPath(shocks[1]));
  await hit(q(".back"));
  await page.waitForURL(base + "/events/");
  await family.selectOption("travel");
  assert.equal(await q(".directory li:visible").count(),97);
  await family.selectOption("depth");
  await comparison.selectOption("fine");
  await page.getByText(/No matches/).waitFor();
  await hit(button("Clear"));
  await page.getByText("106 of 106 events").waitFor();
  await field.fill("Tocopilla");
  await hit(q(".directory li:visible a").first());
  await page.getByRole("link", {name:/Compare offshore depths/}).waitFor();
  assert.equal(await q("main").getByText("Open travel time map", {exact:false}).count(),0);
  for (const path of ["/methods/","/data/","/developers/","/mcp/"]) {
    await page.goto(base+path);
    await snap(path.split("/").filter(Boolean).at(-1));
  }
  await page.getByRole("heading", {name:"Local tsunami MCP server"}).waitFor();
  assert.equal(await q('main pre code').first().textContent(), '{"name":"events","arguments":{"query":"Tohoku"}}');
  const noScript = await browser.newPage({javaScriptEnabled:false});
  await noScript.goto(base);
  await noScript.locator('main a[href="/events/"]').first().click();
  assert.equal(await noScript.locator(".directory li").count(),events.length);
  await noScript.locator(".directory li a").first().click();
  assert.equal(await noScript.locator("main .action").getAttribute("href"),mapPath(events[0].id));
  for (const path of ["/events/unknown/","/missing.bin","/data/events.json","/stations.index","/api/mcp","/mcp/tools"]) {
    assert.equal((await page.request.get(base + path)).status(),404,path);
  }
  assert.deepEqual(errors,[]);
  console.log("Discovery passed", mobile ? "WebKit touch" : "Chromium desktop");
} finally {
  await browser.close();
}
