import {createRequire} from 'node:module';
import assert from 'node:assert/strict';
const pw=createRequire(import.meta.url)(process.env.PLAYWRIGHT_MODULE),mobile=process.argv.includes('--mobile'),browser=await (mobile?pw.webkit:pw.chromium).launch(),base=process.argv.includes('--static')?'http://127.0.0.1:4173':'http://127.0.0.1:4413';
const page=await browser.newPage({...(mobile?pw.devices['iPhone 13']:{}),viewport:mobile?{width:320,height:568}:{width:1366,height:768},deviceScaleFactor:1,reducedMotion:'reduce'});
page.setDefaultTimeout(5000);
const q=s=>page.locator(s),btn=name=>page.getByRole('button',{name,exact:true}),hit=async a=>mobile?a.tap():a.click(),wait=n=>page.waitForTimeout(n),pick=page.getByRole('combobox',{name:'Event',exact:true}),snap=async n=>{if(process.env.SHOTS)await page.screenshot({path:`${process.env.SHOTS}/${n}${mobile?"m":"d"}.png`})},go=id=>page.goto(base+'/demos.html?view=explore&event='+id),trigger=q('.story-grid-trigger'),range=q('.story-clockbar input[type=range]:enabled'),shot=()=>range.inputValue();
await page.route(/^https?:/,r=>r.request().url().startsWith(base+'/')?r.continue():r.abort());
page.on('pageerror',e=>{process.exitCode=1;console.error('ERROR',e.message)});page.on('response',r=>{if(r.status()>=400)console.log('HTTP',r.status(),r.url())});

try {
  await page.goto(base);
  const tour=btn('Take the tour'),dialog=q('dialog[open]');
  await tour.waitFor();
  await wait(400);await snap('front');
  if (process.argv.includes('--static')) {
    const github=q('.project-github');
    assert.equal(await github.getAttribute('href'),'https://github.com/sardorsob/Tsunami-Propagation');
    const box=await github.boundingBox();
    assert(box && box.height>=44 && box.x>=0 && box.x+box.width<=page.viewportSize().width);
    await hit(tour);
    await hit(dialog.getByRole('link',{name:'Event guides'}));
    await q('.directory').waitFor();
    const links=q('.directory a');
    assert.equal(await links.count(),106);
    const search=page.getByRole('searchbox');
    await search.fill('no such event');
    assert.equal(await q('.directory a:visible').count(),0);
    await search.fill('Tohoku 2011');
    assert.equal(await q('.directory a:visible').count(),1);
    await hit(links.filter({hasText:'Tōhoku'}));
    await hit(q('.open'));
    await trigger.waitFor();
    assert.equal(await pick.inputValue(),'official20110311054624120_30');
    await hit(btn('Help'));
    await hit(dialog.getByRole('link',{name:'Local MCP setup'}));
    await page.getByRole('heading',{name:'Local tsunami MCP server'}).waitFor();
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    await hit(page.getByRole('link',{name:'Interactive map'}));
    await tour.waitFor();
  }
  assert.equal(await q('.ladder-sort,.events-filter').count(),0);
  await hit(tour);
  await dialog.waitFor();
  await snap('guide');
  await hit(btn('Next'));
  await hit(btn('Next'));
  await hit(btn('Finish'));
  assert.equal(await dialog.count(),0);
  if(!mobile)assert(await tour.evaluate(el=>el===document.activeElement));
  await hit(btn('Share'));
  const link=q('input[aria-label="Event link"]');
  assert.equal(await link.inputValue(),base+'/demos.html?view=explore&event=official20110311054624120_30');
  await hit(btn('Copy event link'));
  await dialog.getByRole('status').filter({hasText:/copied|selected link/}).waitFor();
  await hit(btn('Close'));
  await go('official20110311054624120_30');
  await trigger.waitFor();await wait(400);await snap('map');
  const help=btn('Help');
  await hit(help);
  await page.keyboard.press('Escape');
  assert.equal(await dialog.count(),0);
  await hit(trigger);
  await btn('Difference').waitFor();
  await hit(help);await page.keyboard.press('Escape');
  await btn('Difference').waitFor();
  await page.keyboard.press('Escape');
  await go("usp000juhz");
  await hit(btn('Share'));
  assert.equal(await link.inputValue(),base+'/demos.html?view=explore&event=usp000juhz');
  await hit(btn('Close'));
  await hit(help);await hit(btn('Next'));
  await dialog.getByText('Compare the seafloor').waitFor();
  await hit(btn('Finish'));
  await hit(help);
  await hit(page.getByRole('link',{name:'Methods, sources and limitations'}));
  await q('h1').waitFor();
  await hit(q('summary'));
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await hit(page.getByRole('link',{name:'← All events'}));await tour.waitFor();
  if (process.argv.includes('--static')) {
    // The SVG definition can be correct while WebKit still paints the last comparison.
    // Check the screen itself at a fixed, broad travel front.
    await go("us6000qw60&t=8");
    await range.waitFor();
    const blueArea = async () => {
      const png = await page.screenshot();
      return page.evaluate(async bytes => {
        const image = await createImageBitmap(new Blob([Uint8Array.from(bytes)], {type:"image/png"}));
        const canvas = document.createElement("canvas");
        canvas.width = image.width;
        canvas.height = image.height;
        const ctx = canvas.getContext("2d");
        ctx.drawImage(image, 0, 0);
        image.close();
        const pixels = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
        let count = 0;
        for (let i=0; i<pixels.length; i+=4) {
          if (pixels[i] === 36 && pixels[i+1] === 151 && pixels[i+2] === 227) count++;
        }
        return count;
      }, [...png]);
    };
    await wait(500);
    const level = await shot(), before = await blueArea();
    assert(before > 1000, "Missing travel layer");
    await hit(trigger);
    await q(".story-grid-compare").waitFor();
    await wait(500);
    assert(await blueArea() < before / 2, "Comparison did not replace travel layer");
    await page.keyboard.press("Escape");
    await trigger.waitFor();
    await wait(500);
    assert.equal(await shot(), level);
    assert(await blueArea() > before * .95, "Travel layer did not repaint after comparison");
  }
  await page.emulateMedia({reducedMotion:'no-preference'});
  await go('official20110311054624120_30&t=2');
  await trigger.waitFor();
  const play=q('.story-play');
  if(!/^Pause/.test(await play.getAttribute('aria-label')))await hit(play);
  await q('.story-play[aria-label^="Pause"]').waitFor();
  await hit(help);
  await dialog.waitFor();
  const stopped=await shot();await wait(650);
  assert.equal(await shot(),stopped);
  await hit(btn('Close'));
  await q('.story-play[aria-label^="Play"]').waitFor();
  console.log('guide passed');
}finally{await browser.close()}
