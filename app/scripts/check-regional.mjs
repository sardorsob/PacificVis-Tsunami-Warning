// Run against local samples with verified regional assets.
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const base = new URL(process.argv[2]);
assert(base.protocol === "http:" && ["127.0.0.1", "localhost"].includes(base.hostname));
const { chromium, webkit, devices } = createRequire(import.meta.url)(process.env.PLAYWRIGHT_MODULE ?? "playwright");
const mobile = process.argv.includes("--mobile");
const browser = await (mobile ? webkit : chromium).launch();
try {
  const page = await browser.newPage({ ...(mobile ? devices["iPhone 13"] : {}), viewport: mobile
    ? {width:320, height:451} : {width:1280,height:850}, reducedMotion: "reduce" });
  page.setDefaultTimeout(9000);
  await page.route(/^https?:/, r => new URL(r.request().url()).origin === base.origin ? r.continue() : r.abort());
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  const button = name => page.getByRole("button", { name, exact: true });
  const hit = name => mobile ? button(name).tap() : button(name).click();
  const trigger = "Compare regional waves";
  for (const [id, name, duration] of [["usp000juhz","Haida Gwaii",90],["usp000fshy","Tocopilla",60],["usp000jrsw","Hojancha",45]]) {
    await page.goto(new URL("/demos.html?view=explore&event="+id, base).href);
    await button(trigger).waitFor();
    const playback = page.getByRole("slider",{name:"Model progression"});
    const step = await playback.inputValue();
    await hit(trigger);
    const dialog = page.getByRole("dialog",{name});
    await dialog.locator("canvas").waitFor();
    assert.equal(await dialog.locator("dd").count(),3);
    assert(await dialog.evaluate(el => el.scrollWidth <= el.clientWidth+1));
    if(process.env.REGIONAL_SCREENSHOTS) await page.screenshot({path:process.env.REGIONAL_SCREENSHOTS+"/"+id+(mobile?"-small":"")+".png"});
    const map = dialog.locator("canvas");
    const location = dialog.locator(".rw-details strong");
    const initial = await location.innerText();
    await map.focus(); await page.keyboard.press("ArrowLeft");
    assert.notEqual(await location.innerText(),initial);
    await map.click();
    await dialog.getByRole("button", {name:/Locate/}).click();
    assert.equal(await location.innerText(),initial);
    for (const field of ["GEBCO","Difference","ETOPO"]) {
      await hit(field);
      assert.equal(await button(field).getAttribute("aria-pressed"),"true");
      if (field === "Difference") {
        const mask = dialog.getByRole("checkbox");
        assert(await mask.isChecked());
        if(process.env.REGIONAL_SCREENSHOTS) await page.screenshot({path:process.env.REGIONAL_SCREENSHOTS+"/"+id+(mobile?"-small":"")+"-gap.png"});
        await mask.uncheck();
        assert(!await mask.isChecked());
      }
    }
    const slider = dialog.getByRole("slider");
    await slider.focus(); await page.keyboard.press("Home");
    assert.equal(await slider.inputValue(),"5");
    await page.keyboard.press("End");
    assert.equal(await slider.inputValue(),String(duration));
    await page.keyboard.press("Escape");
    await dialog.waitFor({state:"detached"});
    await page.waitForFunction(text => document.activeElement.textContent === text,trigger);
    assert.equal(await playback.inputValue(),step);
    await hit(trigger);
    await dialog.locator("canvas").waitFor();
    await hit("Close");
    await dialog.waitFor({state:"detached"});
    assert.equal(await playback.inputValue(),step);
    console.log(name, "verified");
  }
  assert.deepEqual(errors,[]);
} finally { await browser.close(); }
