import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
const {chromium,webkit}=createRequire(import.meta.url)(process.env.PLAYWRIGHT_MODULE || "playwright");
const mobile=process.argv.includes("--mobile");
const base=new URL(process.argv[2]);
assert.equal(base.hostname,'127.0.0.1');
const browser=await(mobile?webkit:chromium).launch();
try {
 const page=await browser.newPage({viewport:mobile?{width:360,height:780}:{width:1280,height:850},hasTouch:mobile});
 page.setDefaultTimeout(8000);
 const errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 page.on('console',m=>{if(m.type()==='error')errors.push(m.text())});
 await page.route(/^https?:/,r=>new URL(r.request().url()).origin===base.origin?r.continue():r.abort());
 await page.goto(base.href);
 const ready=async()=>{await page.locator('#loading').waitFor({state:'hidden'});};
 const snap=async name=>{if(process.env.ATLAS_SHOTS)await page.screenshot({caret:'initial',fullPage:true,path:process.env.ATLAS_SHOTS+'/'+name+(mobile?'-mobile':'')+'.png'})};
 await ready();
 await snap("atlas");
 assert.equal(await page.locator('#mobile option').count(),49);
 assert.equal(await page.locator('#list button').count(),49);
 await page.click('#play');
 await page.waitForFunction(()=>Number(document.querySelector('#clock').value)>60);
 await page.click('#play');
 await page.locator('canvas').focus();await page.keyboard.press("ArrowRight");
 assert.match(await page.innerText('#readout'),/°/);
 await page.click('#zoom');
 assert(await page.locator('#viewport').evaluate(e=>e.scrollWidth>e.clientWidth));
 await page.click('#zoom');
 await page.click('#diff');assert(await page.locator('#player').isHidden());
 await snap('compare');
 await page.click('#about');await page.locator('dialog').waitFor();
 await page.keyboard.press('Escape');
 if(!mobile){
    await page.fill('#search','tohoku');
    assert.equal(await page.locator('#list button').count(),1);
    await page.fill('#search','1998');
    await page.click('#list button');
    await ready();
    assert.match(await page.innerText('#note'),/slump/);
 }
 for(const id of ['usp000jrsw','usp000fshy','usp000juhz']){
   if(mobile)await page.selectOption('#mobile',id);
   else {await page.fill('#search',id);await page.click('#list button')}
   await ready();assert(await page.locator('#player').isHidden());
   await page.click('#b');await page.click('canvas');await page.click('#diff');
   assert.match(await page.innerText('#note'),/Depth only/);
   await snap(id);
 }
 if(!mobile && process.argv.includes('--all')){
    let n=0;
    const events=await (await page.request.get(base+'events.json')).json();
    for(const e of events){
      await page.fill('#search',e.id);await page.click('#list button');await ready();
      for(const kind of e.modes){
        if(await page.inputValue('#mode')!==kind)await page.selectOption('#mode',kind);
        await ready();
        assert.equal(await page.innerText('#title'),e.label);
        await page.click('#diff');await page.click('#b');n++;
      }
    }
    assert.equal(n,211);console.log(n,'layers loaded');
 }
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 assert.deepEqual(errors,[]);
 console.log(mobile?'Mobile':'Desktop','passed');
} finally {await browser.close()}
