import {createRequire} from 'node:module';
import assert from 'node:assert/strict';
const pw=createRequire(import.meta.url)(process.env.PLAYWRIGHT_MODULE),mobile=process.argv.includes('--mobile'),browser=await (mobile?pw.webkit:pw.chromium).launch(),base='http://127.0.0.1:4401';
const page=await browser.newPage({...(mobile?pw.devices['iPhone 13']:{}),viewport:mobile?{width:390,height:664}:{width:1366,height:768},deviceScaleFactor:1,reducedMotion:'reduce'});
page.setDefaultTimeout(5000);
const q=s=>page.locator(s),btn=name=>page.getByRole('button',{name,exact:true}),hit=async a=>mobile?a.tap():a.click(),wait=n=>page.waitForTimeout(n),pick=page.getByRole('combobox',{name:'Event',exact:true}),snap=async n=>page.screenshot({path:'./'+n+(mobile?'m':'d')+'.png'}),go=id=>page.goto(base+'/demos.html?view=explore&event='+id),trigger=q('.story-grid-trigger'),range=q('.story-clockbar input[type=range]:enabled'),shot=()=>range.inputValue();
await page.route(/^https?:/,r=>r.request().url().startsWith(base+'/')?r.continue():r.abort());
page.on('pageerror',e=>console.log('ERROR',e.message));page.on('response',r=>{if(r.status()>=400)console.log('HTTP',r.status(),r.url())});

try{
const id='official20110311054624120_30';
await go(id);await trigger.waitFor();assert.equal(await btn('Add lens B').count(),0);await hit(trigger);await q('#story-world image[href^="data:image/png"]').waitFor({state:'attached'});await page.keyboard.press('Escape');await trigger.waitFor();
await page.goto(base+'/?view=paired&event='+id+'&selected=1617760&pinned=9419750&layer=stations');await page.getByText(/No station time series/).waitFor();assert.equal(await q('.record-chart').count(),0);console.log('No station data in isolated build');
await go("usp000juhz");await hit(trigger);await q('dialog canvas').waitFor();await page.keyboard.press("Escape");console.log("depth passed");
}finally{await browser.close()}
