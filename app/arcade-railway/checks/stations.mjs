import {createRequire} from 'node:module';
import assert from 'node:assert/strict';
const pw=createRequire(import.meta.url)(process.env.PLAYWRIGHT_MODULE),mobile=process.argv.includes('--mobile'),browser=await (mobile?pw.webkit:pw.chromium).launch(),base='http://127.0.0.1:4400';
const page=await browser.newPage({...(mobile?pw.devices['iPhone 13']:{}),viewport:mobile?{width:390,height:664}:{width:1366,height:768},deviceScaleFactor:1,reducedMotion:'reduce'});
page.setDefaultTimeout(5000);
const q=s=>page.locator(s),btn=name=>page.getByRole('button',{name,exact:true}),hit=async a=>mobile?a.tap():a.click(),wait=n=>page.waitForTimeout(n),pick=page.getByRole('combobox',{name:'Event',exact:true}),snap=async n=>page.screenshot({path:'./'+n+(mobile?'m':'d')+'.png'}),go=id=>page.goto(base+'/demos.html?view=explore&event='+id),trigger=q('.story-grid-trigger'),range=q('.story-clockbar input[type=range]:enabled'),shot=()=>range.inputValue();
await page.route(/^https?:/,r=>r.request().url().startsWith(base+'/')?r.continue():r.abort());
page.on('pageerror',e=>console.log('ERROR',e.message));page.on('response',r=>{if(r.status()>=400)console.log('HTTP',r.status(),r.url())});

const sets=JSON.parse((await import('node:fs')).readFileSync('./local-only/stations.index'));
const A=q('select[aria-label="Station A"]'),B=q('select[aria-label="Pinned reference B"]'),card=q('.story-card--selected'),requests=new Set;
page.on('response',r=>{if(r.status()===200&&r.url().endsWith('.trace'))requests.add(r.url())});
try{
await page.goto(base+'/?view=events&has=records');await pick.waitFor();console.log('filtered',await q('.events-row').count());
for(const [id,m] of Object.entries(sets)){
try{
const ids=Object.keys(m.files);
await page.goto(base+'/?view=paired&event='+id+'&selected='+ids[0]+'&pinned='+ids[1]+'&layer=stations&cmp=1');
await q('.paired-settings summary').click();await A.waitFor();
assert.equal(await pick.inputValue(),id);
for(const i of ids){
await A.selectOption(i);
await page.waitForFunction(v=>{const c=document.querySelector('.story-card--selected');return c?.querySelector('h2')?.textContent.includes(v)&&c.querySelector('.record-chart')&&c.querySelector('button[aria-label^="Rows & sources"]:enabled')},i);
assert.equal(await A.inputValue(),i);
}
await B.selectOption(ids[0]);await q('.story-card--pinned .record-chart').waitFor({state:'attached',timeout:1700});
await hit(card.locator('button[aria-label^="Rows & sources"]'));await q('dialog[open]').waitFor();await page.keyboard.press('Escape');await q('dialog').waitFor({state:'detached'});
await hit(btn('Map'));await btn('Station records').waitFor({state:'attached'});await btn('Remove lens B').waitFor({state:'attached'});
await q('button[aria-label^="Make "]:enabled').first().waitFor({state:'attached'});
const old=new URL(page.url()).searchParams;assert.equal(old.get('pinned'),ids[0]);await hit(q('button[aria-label^="Make "]:enabled').first());await wait(160);
assert.equal(new URL(page.url()).searchParams.get('selected'),ids[0]);await page.reload();await btn('Remove lens B').waitFor({state:'attached'});await wait(150);
assert.equal(new URL(page.url()).searchParams.get('selected'),ids[0]);
console.log('PASS',id,ids.length)
}catch(e){console.log('FAIL',id,e.message.slice(0,270));await snap('stationfail');break}
}
console.log('unique',requests.size)
}finally{await browser.close()}
