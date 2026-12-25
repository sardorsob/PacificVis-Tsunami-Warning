import {createRequire} from 'node:module';
import assert from 'node:assert/strict';
const pw=createRequire(import.meta.url)(process.env.PLAYWRIGHT_MODULE),mobile=process.argv.includes('--mobile'),browser=await (mobile?pw.webkit:pw.chromium).launch(),base=process.argv.includes('--static')?'http://127.0.0.1:4173':'http://127.0.0.1:4400';
const page=await browser.newPage({...(mobile?pw.devices['iPhone 13']:{}),viewport:mobile?{width:390,height:664}:{width:1366,height:768},deviceScaleFactor:1,reducedMotion:'reduce'});
page.setDefaultTimeout(10000);
const q=s=>page.locator(s),btn=name=>page.getByRole('button',{name,exact:true}),hit=async a=>mobile?a.tap():a.click(),wait=n=>page.waitForTimeout(n),pick=page.getByRole('combobox',{name:'Event',exact:true}),snap=async n=>page.screenshot({path:'./'+n+(mobile?'m':'d')+'.png'}),go=id=>page.goto(base+'/demos.html?view=explore&event='+id),trigger=q('.story-grid-trigger'),range=q('.story-clockbar input[type=range]:enabled'),shot=()=>range.inputValue();
await page.route(/^https?:/,r=>r.request().url().startsWith(base+'/')?r.continue():r.abort());
page.on('pageerror',e=>{process.exitCode=1;console.error('ERROR',e.message)});page.on('response',r=>{if(r.status()>=400)console.log('HTTP',r.status(),r.url())});
const labels=['Grid products','Resolution','Starting cell','Bathymetry at 6′','Fine grids 2′','Coastal 4′','Point source 2′'];
const names=['product','scale','source','bathymetry','fine','coastal','point'],requests=[];
page.on('response',r=>{if(r.url().endsWith('.bin'))requests.push(r.url().split('/').at(-1))});
try{
await page.goto(base+'/demos.html?view=events');
await pick.waitFor();const ids=await pick.locator('option').evaluateAll(l=>l.map(e=>e.value));
const index=process.argv.includes('--static')
  ? new URL('../../atlas/screened.json',import.meta.url)
  : './build/app/src/demos/screened.json';
const expected=JSON.parse((await import('node:fs')).readFileSync(index)).events;
assert.deepEqual([...new Set(ids)].sort(),expected.map(e=>e.id).sort());
const click=a=>a.evaluate(e=>e.click());
for(const id of ids){const e=expected.find(x=>x.id===id),depth=e.family==='depth',start=Date.now();
try{
await pick.selectOption(id);await trigger.waitFor();if(!depth)await range.waitFor();
const type=await trigger.innerText();if(!depth){const prev=await q('#story-world image[href^="blob:"]').first().getAttribute('href');await range.press("ArrowRight");await page.waitForFunction(prev=>{const im=document.querySelector('#story-world image[href^="blob:"]');return im&&im.getAttribute('href')!==prev},prev);await wait(60)}const before=depth?null:await shot();await hit(trigger);
let kinds=[];
if(type.includes('regional')){await q('dialog canvas').waitFor();assert(depth);kinds.push('depth');await hit(q('dialog canvas'));await q('dialog canvas').press('ArrowRight');for(const b of await q('dialog [aria-pressed]').all()){await hit(b);assert.equal(await b.getAttribute('aria-pressed'),'true')}await hit(btn('Locate epicenter'));}
else{
const panel=q('.story-grid-compare'),active=await panel.locator('button[aria-pressed=true]').allTextContents();
const pairs=(await panel.locator('button:enabled').allTextContents()).filter(s=>labels.includes(s)).sort((a,b)=>Number(active.includes(b))-Number(active.includes(a)));
assert(pairs.length>0);
for(const pair of pairs){
if(!active.includes(pair))await click(btn(pair));
await page.waitForFunction(()=>document.querySelector('#story-world image[href^="data:image/png"]')&&!document.querySelector('.story-grid-compare [role=status]'));
const kind=names[labels.indexOf(pair)]; assert.equal(requests.at(-1),id+'.'+kind+'.bin');kinds.push(kind);
for(const b of await panel.locator('.story-grid-compare__grids button').all()){await click(b);await page.waitForFunction(()=>document.querySelector('#story-world image[href^="data:image/png"]')&&!document.querySelector('.story-grid-compare [role=status]'));assert.equal(await b.getAttribute('aria-pressed'),'true');if(await range.count())await range.press('ArrowRight')}

}
}
await page.keyboard.press('Escape');await trigger.waitFor();
await page.waitForFunction(()=>document.activeElement.matches('.story-grid-trigger'));
assert.deepEqual(kinds.sort(),e.modes.slice().sort());if(!depth)assert.equal(await shot(),before);assert.equal(await pick.inputValue(),id);
console.log('PASS',Date.now()-start,id,type,kinds.join(','));
}catch(e){process.exitCode=1;console.log('FAIL',id,e.message.slice(0,350));await snap(id);await page.goto(base+'/demos.html?view=events');}
}
assert.deepEqual([...new Set(requests)].sort(),expected.flatMap(e=>e.modes.map(m=>e.id+"."+m+".bin")).sort());
console.log('files',requests.length,new Set(requests).size)
}finally{await browser.close()}
