// SPDX-License-Identifier: GPL-3.0-or-later
// Check the portable comparison with local files, no network or web server.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

async function exercise(file, output) {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM });
  try {
    const context = await browser.newContext({ offline: true });
    const errors = [];
    const page = await context.newPage();
    context.on("request", req => {
      if (/^https?:/.test(req.url())) errors.push(req.url());
    });
    page.on("pageerror", e => errors.push(String(e)));
    page.setDefaultTimeout(25000);
    await page.setContent(fs.readFileSync(file, "utf8"), {timeout:120000});
    assert.deepEqual(errors, []);
    const pick = (id,key) => page.locator("#"+id+" button[data-key='"+key+"']").click();
    const keys = id => page.locator("#"+id+" button").evaluateAll(bs=>bs.map(b=>b.dataset.key));
    const names = await keys("subjects");
    const views = await keys("views");
    assert.deepEqual(names,["Mio","Sora","Ink","Cel","Wash","Jewel"]);
    assert.deepEqual(views,["front","turn","oblique","profile","blink","joy"]);
    const fit = async () => {
      const result=await page.evaluate(async () => {
        const pictures=[...document.querySelectorAll("figure img")];
        await Promise.all(pictures.map(i=>i.decode()));
        return {width:document.documentElement.scrollWidth<=innerWidth,
          size:pictures.map(i=>[i.naturalWidth,i.naturalHeight]),
          equal:Math.round(pictures[0].width)===Math.round(pictures[3].width)};
      });
      assert(result.width && result.equal);
      assert.deepEqual(result.size,Array(4).fill([887,887]));
    };
    for(const width of [1480,390]){
      await page.setViewportSize({width,height:950});
      await pick("subjects","Mio");
      await pick("views","front");
      await page.click("#crop");
      await fit();
      if(output)await page.screenshot({path:path.join(output,"gallery-"+width+".png"),fullPage:true});
      assert(await page.locator("#decision").isHidden());
      assert.equal(await page.locator("figure figcaption b").nth(1).textContent(),"候補 1");
      const order=()=>page.locator("figure img").evaluateAll(images=>images.map(i=>i.src.slice(-138)));
      const previous=await order();
      await page.click("#shuffle");
      const changed=await order();
      assert.notDeepEqual(changed,previous);
      await page.locator(".inspect").nth(1).click();
      await page.locator("#zoomImg").evaluate(i=>i.decode());
      await page.keyboard.press("Escape");
      assert(await page.locator("dialog").isHidden());
      await page.click("#reveal");
      assert(await page.locator("#decision").isVisible());
      assert.deepEqual(await order(),changed);
      assert.equal(await page.locator("figure.active").count(),1);
      assert.equal(await page.locator(".score").count(),3);
      await page.click("#full");
      await fit();
      if(output)await page.screenshot({path:path.join(output,"scores-"+width+".png"),fullPage:true});
      await page.keyboard.press("ArrowRight");
      assert.equal(await page.locator("#views button[aria-pressed=true]").getAttribute("data-key"),"turn");
      await page.click("#crop");
      for (const phase of ["first","final"]){
       await pick("rounds",phase);
       assert((await page.locator("#winner").textContent()).includes(phase==="first"?"初回首位":"採用"));
       for(const name of names){
        await pick("subjects",name);
        for(const view of views){
          await pick("views",view);
          await fit();
          assert((await page.locator("#reason").textContent()).length>8);
        }
      }
      }
      await page.click("#reveal");
    }
    assert.deepEqual(errors,[]);
    console.log("Face review passed at 390px and 1480px. Both rounds and all 72 selections, zoom, order and reveal work offline.");
  }finally{await browser.close()}
}
exercise(...process.argv.slice(2)).catch(err=>{console.error(err);process.exitCode=1});
