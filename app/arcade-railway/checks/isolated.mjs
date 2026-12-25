import {createRequire} from 'node:module';
import assert from 'node:assert/strict';
const pw=createRequire(import.meta.url)(process.env.PLAYWRIGHT_MODULE),mobile=process.argv.includes('--mobile'),browser=await (mobile?pw.webkit:pw.chromium).launch(),base=process.argv.includes('--static')?'http://127.0.0.1:4173':'http://127.0.0.1:4401';
const page=await browser.newPage({...(mobile?pw.devices['iPhone 13']:{}),viewport:mobile?{width:390,height:664}:{width:1366,height:768},deviceScaleFactor:1,reducedMotion:'reduce'});
page.setDefaultTimeout(5000);
const q=s=>page.locator(s),btn=name=>page.getByRole('button',{name,exact:true}),hit=async a=>mobile?a.tap():a.click(),wait=n=>page.waitForTimeout(n),pick=page.getByRole('combobox',{name:'Event',exact:true}),snap=async n=>page.screenshot({path:'./'+n+(mobile?'m':'d')+'.png'}),go=id=>page.goto(base+'/demos.html?view=explore&event='+id),trigger=q('.story-grid-trigger'),range=q('.story-clockbar input[type=range]:enabled'),shot=()=>range.inputValue();
await page.route(/^https?:/,r=>r.request().url().startsWith(base+'/')?r.continue():r.abort());
page.on('pageerror',e=>{process.exitCode=1;console.error('ERROR',e.message)});page.on('response',r=>{if(r.status()>=400)console.log('HTTP',r.status(),r.url())});

try{
const id='official20110311054624120_30';
await go(id);await trigger.waitFor();assert.equal(await btn('Add lens B').count(),0);await hit(trigger);await q('#story-world image[href^="data:image/png"]').waitFor({state:'attached'});await page.keyboard.press('Escape');await trigger.waitFor();
await page.goto(base+'/?view=paired&event='+id+'&selected=1617760&pinned=9419750&layer=stations');await page.getByText(/No station time series/).waitFor();assert.equal(await q('.record-chart').count(),0);console.log('No station data in isolated build');
await go("usp000juhz");await hit(trigger);await q('dialog canvas').waitFor();await page.keyboard.press("Escape");console.log("depth passed");
if (process.argv.includes('--static')) {
  const { gzipSync, gunzipSync } = await import('node:zlib');
  const url=base+'/'+id+'.product.bin';
  const compressed=await (await page.request.get(url)).body();
  const decoded=gunzipSync(compressed);
  const headers={'Content-Type':'application/octet-stream'};
  // A CDN may return decoded bytes. Re-encoded changes must still fail the map pin.
  await page.route(url,r=>r.fulfill({headers,body:decoded}));
  await go(id);
  await range.waitFor();
  await page.unroute(url);
  decoded[100]^=1;
  for(const response of [{status:404},{headers,body:gzipSync(decoded)},{headers,body:compressed.subarray(0,50)}]){
    await page.route(url,r=>r.fulfill(response));
    await go(id);
    await btn('Retry simulation').waitFor();
    await page.unroute(url);
    await hit(btn('Retry simulation'));
    await range.waitFor();
  }
  console.log('Decoded input, missing and damaged maps, and retry passed');
}
}finally{await browser.close()}
