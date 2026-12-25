// Run against a local preview with PLAYWRIGHT_MODULE pointing at playwright-core.
import {createRequire} from "node:module";
import assert from "node:assert/strict";
const pw=createRequire(import.meta.url)(process.env.PLAYWRIGHT_MODULE);
const base=process.argv[2] ?? "http://127.0.0.1:4173";
const event="official20110311054624120_30";
for(const [engine,width,height] of [["chromium",1440,900],["webkit",390,844],["webkit",320,568]]){
  const browser=await pw[engine].launch(engine==="webkit" && process.env.WEBKIT_PATH ? {executablePath:process.env.WEBKIT_PATH}:{});
  try{
    const p=await browser.newPage({viewport:{width,height},hasTouch:width<500});
    const errors=[];
    p.on("pageerror",e=>errors.push(e.message));
    const click=async name=>{
      const button=p.getByRole("button",{name,exact:true}).first();
      await (width<500?button.tap():button.click());
    };
    p.setDefaultTimeout(12000);
    let hits=0;
    await p.route("https://api.tidesandcurrents.noaa.gov/**",r=>{
      hits++;
      const id=new URL(r.request().url()).searchParams.get("station");
      return r.fulfill({json:{metadata:{id},data:[{t:"2011-03-11 06:00",v:"0"},{t:"2011-03-11 06:01",v:"1"}]}});
    });
    await p.route("https://www.ngdc.noaa.gov/**",r=>{
      const q=new URL(r.request().url()).searchParams;
      const page=Number(q.get("page"));
      const item={id:page,tsunamiEventId:Number(q.get("tsunamiEventId")),typeMeasurementId:2,publish:true,
        locationName:page===1?"Test harbor":"Second gauge",maxWaveArrMin:42,maxWaveArrDay:11,maxWaveArrHour:5};
      return r.fulfill({json:{page,totalPages:2,totalItems:2,items:[item]}});
    });
    await p.goto(base+"/");
    await click("Compare events");
    await p.locator("dialog.duel[open]").waitFor();
    assert(await p.locator("dialog.duel").evaluate(d=>d.clientWidth===innerWidth && d.clientHeight===innerHeight && d.scrollWidth<=innerWidth));
    await click("Close");
    assert.equal(hits,0);
    await p.goto(base+"/demos.html?view=explore&event="+event);
    await p.locator(".lens-data .record-chart").waitFor();
    assert.equal(await p.locator(".lens-tiles i").count(),81);
    assert.equal(await p.locator(".lens-data .lens-bins span").count(),60);
    assert.deepEqual(await p.locator(".story-views>button").allTextContents(),
      ["Map","Compare records","Compare events","Reported times","Help","Share"]);
    assert(await p.locator(".story-views>button").evaluateAll(bs=>bs.every(b=>b.scrollWidth<=b.clientWidth+1)));
    if(width===1440){
      await p.mouse.move(420,135);
      await p.locator(".lens-data h2").filter({hasText:"Pointer"}).first().waitFor();
      await p.mouse.move(120,80);
    }
    await click("Compare events");
    const dialog=p.locator("dialog.duel");
    const ready=()=>dialog.locator('svg image[href^="blob"]').nth(1).waitFor();
    await ready();
    assert.equal(await dialog.locator("select").first().locator("option").count(),97);
    assert(await dialog.evaluate(d=>d.scrollWidth<=d.clientWidth+1));
    await click("Zoom in A");
    await click("Play");
    await p.waitForFunction(()=>document.querySelector(".duel input").value>6);
    await click("Pause");
    await dialog.locator("select").last().selectOption({index:0});
    await ready();
    await p.keyboard.press("Escape");
    await dialog.waitFor({state:"hidden"});
    await p.waitForFunction(()=>document.activeElement.textContent==="Compare events");
    assert.equal(hits,1);
    if(await p.getByRole("button",{name:"Expand panel"}).isVisible())await click("Expand panel");
    await click("Add lens B");
    await p.locator(".lens-data .record-chart").nth(1).waitFor();
    await click("Make primary");
    await p.locator(".lens-data").first().getByText(/Crescent City/).first().waitFor();
    await click("Station records");
    await p.locator(".story-card .record-chart").nth(1).waitFor();
    await click("Compare records");
    await p.locator(".story--paired .story-card .record-chart").nth(1).waitFor();
    await p.reload();
    await p.locator(".story--paired .story-card .record-chart").nth(1).waitFor();
    await click("Reported times");
    await p.locator(".ladder-row").nth(1).waitFor();
    await p.getByRole("searchbox").fill("harbor");
    assert.equal(await p.locator(".ladder-row").count(),1);
    assert.match(await p.locator(".ladder-row").innerText(),/Initial time incomplete/);
    await click("Map");
    await p.locator(".story-views").first().waitFor();
    await p.goto(base+"/");
    await click("Take the tour");
    await p.getByRole("link",{name:/Start guided story/}).click();
    for(let stop=1;stop<=6;stop++){
      const guide=p.locator(".guided-story[open]");
      await guide.waitFor();
      assert.match(await guide.innerText(),new RegExp("STOP "+stop+" / 6"));
      await click("Explore this stop");
      if(stop===4)await p.locator(".story--paired .record-chart").nth(1).waitFor();
      if(stop===5)await p.locator(".ladder-row").first().waitFor();
      await click("Story "+stop+"/6");
      if(stop<6)await guide.getByRole("link",{name:/Next stop/}).click();
      else await click("End tour");
    }
    assert.deepEqual(errors,[]);
    console.log(engine,width,"passed");
  }finally{await browser.close();}
}
