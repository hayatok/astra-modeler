// SPDX-License-Identifier: GPL-3.0-or-later
// node tests/atelier/authoring.cjs BUILD CAPTURE [PINS-OUT] (trusted generated local files only).
const path = require("node:path");
const fs = require("node:fs");
const {chromium} = require("playwright");
const assert = require("node:assert/strict");

(async () => {
  const [folder, frames, pins] = process.argv.slice(2);
  const browser = await chromium.launch({executablePath:process.env.CHROME || undefined});
  try {
    const page = await browser.newPage({viewport:{width:1400,height:950},offline:true});
    page.setDefaultTimeout(6000);
    const errors=[];
    page.on("pageerror",error=>errors.push(String(error)));
    // Serve a few known fixtures in memory. No HTTP server or file:// permission required.
    const origin="http://localhost:45272/";
    const assets=new Map();
    for(const name of ["hair.html","face-guide.html"])assets.set(name,path.join(folder,name));
    for(const name of ["index.html","frame-000001.png","frame-000009.png","frame-000017.png"])
      assets.set(name,path.join(frames,name));
    await page.route("**/*",route=>{
      const url=route.request().url(),asset=assets.get(url.slice(origin.length));
      return url.startsWith(origin)&&asset?route.fulfill({path:asset}):route.abort();
    });
    const go=name=>page.goto(origin+name);
    const save = async button=>{
      const [download] = await Promise.all([page.waitForEvent("download"),page.click(button)]);
      return JSON.parse(fs.readFileSync(await download.path(),"utf-8"));
    };
    await go("hair.html");
    await page.selectOption("#parts","Ripple");
    await page.click("#design summary");
    assert.equal(await page.inputValue("#follows"),"Fall7");
    assert.equal(await page.isDisabled("#joints"),true);
    await page.fill("#fromStation","0.25");
    await page.locator("#fromStation").press("Tab");
    let recipe=await save("#save");
    assert.equal(recipe.extensions[0].id,"concert");
    assert.deepEqual(recipe.lock_style.Ripple.follow_range,[.25,1]);
    await page.click("#copyLock");
    assert.equal(await page.inputValue("#follows"),"");
    await page.selectOption("#follows","Fall7");
    recipe=await save("#save");
    assert.equal(recipe.lock_style.Lock1.follow,"Fall7");
    assert.equal(recipe.lock_style.Lock1.segments,0);
    await go("face-guide.html");
    await page.setInputFiles("#image",path.join(__dirname,"../../examples/styles/Jewel.png"));
    await page.click('[id="set-outer.R"]');
    await page.click('#guard summary');
    assert.equal(await page.inputValue("#limit"),"1.2");
    assert(await page.isDisabled("#del"));
    assert(await page.isDisabled("#recalibrate"));
    await page.fill("#limit","1.6");
    await page.click("#protect");
    const guide=await save("#download");
    assert.deepEqual(guide.portrait.protect,{confirmed:true,tolerances_px:{"outer.L":1,"outer.R":1.6}});
    await page.click("#release");
    assert(!(await page.isDisabled("#del")));
    assert.deepEqual((await save("#download")).portrait.protect.tolerances_px,{"outer.L":1});
    await go("index.html");
    for(const [index,x] of [315,324,299].entries()){
      await page.selectOption("#frames",String(index));
      await page.locator("#render").evaluate(img=>img.decode());
      const box=await page.locator("#render").boundingBox();
      await page.mouse.click(box.x+box.width*(x+.5)/540,box.y+box.height*248.5/480);
    }
    const job=await save("#save");
    assert.equal(job.format,"astra-pins-2");
    assert.deepEqual(job.pins.map(p=>p.capture.frame),[1,9,17]);
    assert.deepEqual(job.pins.map(p=>p.at),[[315,248],[324,248],[299,248]]);
    if(pins)fs.writeFileSync(pins,JSON.stringify(job),{flag:"wx"});
    await page.setViewportSize({width:390,height:820});
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    assert.deepEqual(errors,[]);
    console.log("AUTHORING PASS: hair, protected face, 3 frames");
  } finally {
    await browser.close();
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
