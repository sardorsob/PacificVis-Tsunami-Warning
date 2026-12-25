import {createRequire} from 'node:module';
import assert from 'node:assert/strict';
const pw=createRequire(import.meta.url)(process.env.PLAYWRIGHT_MODULE),mobile=process.argv.includes('--mobile'),browser=await (mobile?pw.webkit:pw.chromium).launch(),base='http://127.0.0.1:4400';
const page=await browser.newPage({...(mobile?pw.devices['iPhone 13']:{}),viewport:mobile?{width:320,height:568}:{width:1366,height:768},deviceScaleFactor:1,reducedMotion:'reduce'});
page.setDefaultTimeout(5000);
const q=s=>page.locator(s),btn=name=>page.getByRole('button',{name,exact:true}),hit=async a=>mobile?a.tap():a.click(),wait=n=>page.waitForTimeout(n),pick=page.getByRole('combobox',{name:'Event',exact:true}),snap=async n=>page.screenshot({path:'./'+n+(mobile?'m':'d')+'.png'}),go=id=>page.goto(base+'/demos.html?view=explore&event='+id),trigger=q('.story-grid-trigger'),range=q('.story-clockbar input[type=range]:enabled'),shot=()=>range.inputValue();
await page.route(/^https?:/,r=>r.request().url().startsWith(base+'/')?r.continue():r.abort());
page.on('pageerror',e=>console.log('ERROR',e.message));page.on('response',r=>{if(r.status()>=400)console.log('HTTP',r.status(),r.url())});

const id='official20110311054624120_30',station=()=>page.goto(base+'/?view=explore&event='+id+'&layer=stations&selected=1617760&pinned=9419750&cmp=1&t=2'),ready=()=>page.waitForFunction(()=>document.querySelectorAll('.story-card .record-chart').length===2),expand=async()=>{if(mobile&&await btn('Expand panel').isVisible())await hit(btn('Expand panel'))};
try{
await station();await ready();await wait(450);assert.equal(await shot(),'2');await snap("small");
await hit(q('.story-play'));await wait(550);assert.equal(await shot(),'3');await page.reload();await ready();console.log('reload',await shot());assert.equal(await shot(),'3');
await expand();await hit(btn("Remove lens B"));await hit(btn('Add lens B'));await ready();
await hit(btn('Travel times'));await trigger.waitFor();await hit(trigger);await q('.story-grid-compare').waitFor();await page.keyboard.press('Escape');await trigger.waitFor();await expand();await hit(btn("Station records"));await ready();console.log('return',await shot(),page.url());assert.equal(await shot(),'3');
await hit(btn('Compare'));await ready();await snap('smallcomparison');await page.goBack();await ready();await page.goForward();await ready();console.log('history',page.url());
for(const mode of ['missing','changed']){
 await page.route('**/*-1617760.trace',async r=>{if(mode==='missing')return r.fulfill({status:404});const a=await r.fetch();const b=await a.body();b[3]^=1;return r.fulfill({status:200,body:b})},{times:1});
 await station();await q('.story-card--selected [role=alert]').waitFor({state:'attached'});await q('.story-card--pinned .record-chart').waitFor({state:'attached'});await expand();await hit(q('.story-card--selected button[aria-label^="Retry"]'));await ready();console.log(mode,'recovered')}
await page.emulateMedia({reducedMotion:'no-preference'});await station();await ready();await hit(q('.story-play'));await wait(690);console.log("playing",await shot(),await q('.story-play').getAttribute('aria-label'));assert(+await shot()>2);await hit(q('.story-play'));await wait(200);const v=await shot();await wait(400);assert.equal(v,await shot());console.log('paused',v);
}finally{await browser.close()}
