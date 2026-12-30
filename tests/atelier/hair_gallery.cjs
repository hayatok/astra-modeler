// SPDX-License-Identifier: GPL-3.0-or-later
// Node + Playwright. Pass the release HTML and an optional --plan-hair index.html.
// Use only with locally generated and verified Astra HTML.
const fs = require("node:fs");
const assert = require("node:assert/strict");
const { chromium } = require("playwright");

async function gallery(page) {
  const keys = id => page.locator("#" + id + " button").evaluateAll(
    buttons => buttons.map(b => b.dataset.key)
  );
  const pick = (id, key) => page.locator("#" + id + ' button[data-key="' + key + '"]').click();
  const checkWidth = async () => assert(await page.evaluate(
    () => document.documentElement.scrollWidth <= innerWidth
  ));
  const decode = selector => page.locator(selector).evaluateAll(
    images => Promise.all(images.map(im => im.decode()))
  );

  const people = await keys("people");
  const angles = await keys("angles");
  assert.deepEqual(people, ["Cel", "Wash", "Jewel", "Ink", "Sora", "Mio"]);
  assert.deepEqual(angles, ["front", "turn", "wide", "far", "back", "high", "crown", "side"]);
  for (const name of people) {
    await pick("people", name);
    for (const angle of angles) {
      await pick("angles", angle);
      await decode("#wall img");
      const columns = ["front", "turn"].includes(angle) ? 3 : 2;
      assert.equal(await page.locator("#wall img").count(), columns);
      await checkWidth();
    }
  }
  await pick("angles", "front");
  await page.locator(".zoom").last().click();
  assert(await page.locator("#zoom").isVisible());
  await decode("#large");
  await page.locator("#dismiss").click();
  await page.selectOption("#switch", "initial");
  assert.match(await page.locator("#wall figcaption").nth(1).innerText(), /自動/);
  await page.selectOption("#mode", "wipe");
  await decode("#slider img");
  await page.locator("#slider input").press("End");
  assert.equal(await page.locator("#slider").evaluate(
    element => element.style.getPropertyValue("--x")
  ), "100%");
  await page.selectOption("#mode", "target");
  assert.equal(await page.locator("#labelA").innerText(), "設定画");
  await pick("angles", "back");
  assert.equal(await page.locator("#mode").inputValue(), "wipe");
  await pick("angles", "front");
  await page.selectOption("#mode", "rows");
  await page.setViewportSize({ width: 390, height: 844 });
  for (const name of people) {
    await pick("people", name);
    await checkWidth();
    const widths = await page.locator("#wall img").evaluateAll(
      items => items.map(im => im.getBoundingClientRect().width)
    );
    assert(Math.min(...widths) > 150 && Math.max(...widths) - Math.min(...widths) < 1);
  }
  await page.selectOption("#mode", "target");
  await checkWidth();
  console.log("Gallery passed for all six subjects, eight views, mobile and desktop.");
}

async function design(page) {
  await page.click("#outlineReport summary");
  const buttons = page.locator("#outlineList button");
  assert.equal(await buttons.count(), 4);
  for (let i = 0; i < 4; i++) {
    const b = buttons.nth(i);
    await b.click();
    const key = await page.locator("#parts").inputValue();
    assert(key && (await b.innerText()).includes(key));
  }
  await page.click("#taperReport summary");
  const taper = page.locator("#taperList button");
  assert.equal(await taper.count(), 11);
  for (const b of await taper.all()) {
    await b.click();
    const key = await page.locator("#parts").inputValue();
    assert(key.startsWith("Veil") && (await b.innerText()).startsWith(key + "　"));
  }
  console.log("All four deviations and eleven fringe checks selected their named clumps.");
}

async function check(review, plan) {
  assert(review);
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM });
  try {
    const context = await browser.newContext({ offline: true, viewport: { width: 1440, height: 960 } });
    const errors = [];
    context.on("request", req => {
      if (/^https?:/.test(req.url())) errors.push(req.url());
    });
    for (const [file, exercise] of [[review, gallery], [plan, design]]) {
      if (!file) continue;
      const page = await context.newPage();
      page.on("pageerror", e => errors.push(String(e)));
      await page.setContent(fs.readFileSync(file, "utf8"));
      await exercise(page);
      assert.deepEqual(errors, []);
      await page.close();
    }
  } finally {
    await browser.close();
  }
}

check(...process.argv.slice(2)).catch(error => {
  console.error(error);
  process.exitCode = 1;
});
