# SPDX-License-Identifier: GPL-3.0-or-later
"""Check a generated comparison report and its controls offline with Playwright."""

import argparse
import json
import shutil
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

p = argparse.ArgumentParser()
p.add_argument("folder", type=Path)
p.add_argument("out", type=Path)
args = p.parse_args()
args.out.mkdir(parents=True, exist_ok=False)
name = "pair.json" if (args.folder / "pair.json").is_file() else "fit.json"
report = json.loads((args.folder / name).read_text(encoding="utf-8"))
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=shutil.which("chromium"), headless=True)
    page = browser.new_page(viewport={"width": 1260, "height": 900}, accept_downloads=True)
    calls = []
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda req: calls.append(req.url.split(":")[0]))
    page.set_content((args.folder / "index.html").read_text(encoding="utf-8"))
    expect(page.locator("#point")).to_contain_text("原点")
    assert page.locator("#variants button").count() == len(report["candidates"])
    post = report.get("recheck")
    for key in ("headline", "finding", "next"):
        assert page.locator("#" + key).inner_text().strip(), key
    if post:
        assert "仕上がり" in page.locator("#headline").inner_text()
    elif report.get("mode") != "pair" and len(report["candidates"]) > 1:
        for index, item in enumerate(report["candidates"][1:], start=1):
            page.locator("#variants button").nth(index).click()
            expected = "比較できます" if item["eligible"] else "保留"
            expect(page.locator("#headline")).to_contain_text(expected)
            assert not any(v in page.locator("#overview").inner_text() for v in ("undefined", "NaN"))
        page.locator("#variants button").first.click()
    assert page.locator("#post").is_visible() == bool(post)
    if post:
        if post.get("angles"):
            page.locator("#angles summary").click()
            assert page.locator("#angles tr").count() == len(post["angles"]) + 1
            assert "24 画素" in page.locator("#angles").inner_text()
            page.screenshot(path=args.out / "angles.png", full_page=True)
            page.locator("#angles summary").click()
        rows = page.locator("#post tr button")
        assert rows.count() == len(report["targets"])
        assert post["stage"]["scene"] in page.locator("#post").inner_text()
        for i in reversed(range(rows.count())):
            rows.nth(i).click()
            expect(page.locator("#point")).to_contain_text("原点")
            assert page.locator("#post tr.focus button").inner_text() == report["targets"][i]["id"]
            assert page.locator("#region").input_value() == str(i)
            assert report["targets"][i]["id"] in page.locator("#title").inner_text()
    if len(report["candidates"]) > 1:
        page.locator("#variants button").nth(1).click()
        expect(page.locator("#point")).to_contain_text("原点")
    if (
        len(report["candidates"]) > 1
        and report["candidates"][0].get("rig")
        and report["candidates"][1].get("rig_delta")
    ):
        panel = page.locator("#why").inner_text()
        delta = report["candidates"][1]["rig_delta"]
        for key in ("removed", "added", "reparented"):
            for changed in delta.get(key, []):
                assert changed in panel, (changed, panel)
    variant = report["candidates"][min(len(report["candidates"]) - 1, 1)]
    value = variant["targets"][report["targets"][0]["id"]]
    assert page.locator("#zoneList .flow").count() == len(value.get("flow", {}))
    defects = value.get("defects", [])
    for kind in ("outside", "missing"):
        assert page.locator("#zoneList ." + kind).count() == sum(d["kind"] == kind for d in defects)
    buttons = page.locator("#zoneList button")
    for i in range(buttons.count()):
        item = buttons.nth(i)
        item.click()
        assert item.get_attribute("aria-pressed") == "true"
        assert page.locator("#diff").get_attribute("aria-pressed") == "true"
        assert page.evaluate("!!focusMark && focusMark.at.length === 2")
        assert page.locator("#zoneList [aria-pressed=true]").count() == 1
    if buttons.count():
        buttons.last.click()
        assert page.evaluate("focusMark === null")
        buttons.first.click()
    page.screenshot(path=args.out / "desk.png", full_page=True)
    for mode in ("ref", "model", "mask", "overlay", "diff"):
        page.locator("#" + mode).click()
        assert page.locator("#" + mode).get_attribute("aria-pressed") == "true"
        assert page.locator("#zoneList [aria-pressed=true]").count() == 0
    page.locator("#map").hover()
    assert "#" in page.locator("#point").inner_text()
    page.locator("#edit summary").click()
    for button in ("remove", "add"):
        page.locator("#" + button).click()
        page.locator("#map").click()
        assert page.locator("#undo").is_enabled()
        page.locator("#undo").click()
        assert page.locator("#reset").is_disabled()
    # Ensure the exported mask actually changed, even if this spot was already foreground.
    before = page.evaluate("pixels.original.reduce((a,b)=>a+b,0)")
    x, y, is_set = page.evaluate("""() => {
      const w=canvas.width,h=canvas.height;
      let min=Infinity,best;
      pixels.valid.forEach((valid,i)=>{
        const x=i%w,y=Math.floor(i/w),dist=(x-w/2)**2+(y-h/2)**2;
        if(valid && dist<min){best=[(x+0.5)/w,(y+0.5)/h,pixels.original[i]];min=dist}
      });
      return best;
    }""")
    page.locator("#remove" if is_set else "#add").click()
    canvas = page.locator("#map")
    rect = canvas.bounding_box()
    canvas.click(position={"x": x * rect["width"], "y": y * rect["height"]})
    after = page.evaluate("edits.get(index).reduce((a,b)=>a+b,0)")
    assert page.locator("#zoneList button:enabled").count() == 0
    assert after < before if is_set else after > before
    expect(page.locator("#amount")).to_contain_text(f"{before} → {after} px")
    for button in ("original", "delta", "revised"):
        page.locator("#" + button).click()
        expect(page.locator("#" + button)).to_have_attribute("aria-pressed", "true")
        expect(page.locator("#off")).to_have_attribute("aria-pressed", "true")
        if button == "delta":
            highlighted = page.evaluate("""() => {
              let n=0; const a=pixels.output.data;
              for(let i=0;i<a.length;i+=4)if((a[i]===70&&a[i+1]===245)||(a[i]===255&&a[i+1]===108))n++;
              return n;
            }""")
            assert highlighted == abs(after - before)
            page.screenshot(path=args.out / "mask.png", full_page=True)
    with page.expect_download() as download:
        page.locator("#download").click()
    download.value.save_as(args.out / "edits.json")
    payload = json.loads((args.out / "edits.json").read_text())
    assert payload["stamp"] == report["stamp"] and payload["format"] == "astra-fit-masks-1"
    runs = payload["masks"][report["targets"][0]["id"]]
    assert sum(runs[1::2]) == after
    print("Mask foreground before and after", before, after)
    page.locator("#reset").click()
    assert page.locator("#delta").is_disabled()
    expect(page.locator("#amount")).to_contain_text(f"{before} → {before} px")
    assert page.locator("#zoneList button:disabled").count() == 0
    page.locator("#edit summary").click()
    expect(page.locator("#off")).to_have_attribute("aria-pressed", "true")
    if len(report["targets"]) > 1:
        page.select_option("#region", "1")
        expect(page.locator("#point")).to_contain_text("原点")
        assert report["targets"][1]["id"] in page.locator("#title").inner_text()
    page.set_viewport_size({"width": 390, "height": 844})
    page.screenshot(path=args.out / "mobile.png", full_page=True)
    assert page.evaluate("document.documentElement.scrollWidth") <= 390
    assert not errors, errors
    assert set(calls) <= {"file", "data", "blob"}, calls
    browser.close()
    print("Local page, image decoding, canvas editing, download and narrow viewport passed")
