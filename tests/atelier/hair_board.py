# SPDX-License-Identifier: GPL-3.0-or-later
"""Drag an SVG guide and save a new design through the real offline editor."""

import json
import os
import shutil
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


def exercise(page, folder, target, wide):
    failures = []
    page.on("pageerror", lambda err: failures.append(err.message))
    page.set_content((folder / "index.html").read_text(encoding="utf-8"))
    assert not failures, failures
    assert page.locator("[data-plane]").count() == 4
    assert page.locator("#inspectEyes").is_visible()
    assert page.locator("#eyesRows tr").count() == 3
    assert page.locator('[data-plane="front"] [data-guide^="eyelid."]').count() == 2
    page.check("#trace")
    assert page.locator(".eye-trace").count() == 2
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    if (folder / "fringe-option.json").exists():
        page.click("#lift")
        assert "→" in page.locator("#eyesRows").inner_text()
        with page.expect_download() as pending:
            page.click("#save")
        saved = target / "fringe.json"
        pending.value.save_as(saved)
        actual = json.loads(saved.read_text())
        expected = json.loads((folder / "fringe-option.json").read_text())
        assert actual == expected
        page.screenshot(path=target / ("lift.png" if wide else "lift-mobile.png"), full_page=True)
        page.click("#undo")
        assert "→" not in page.locator("#eyesRows").inner_text()
        page.click("#lift")
        page.click("#lift")
        assert page.locator("#changes").text_content().startswith("0 ")
        page.click("#none")
    page.uncheck("#trace")
    page.screenshot(path=target / ("wide.png" if wide else "narrow.png"), full_page=True)
    page.locator("#plane").select_option("front")
    page.click("button[data-rank='0']")
    data = json.loads((folder / "hair.json").read_text(encoding="utf-8"))
    assert page.locator("#parts option").count() == 1 + data["counts"]["primary"]
    k = next(key for key in ("Center", "BangR1", "Swell", "Hook") if key in data["clumps"])
    page.select_option("#parts", k)
    path = data["clumps"][k]["path"]
    for _ in range(len(path) - 1):
        page.click("#next")
    assert page.is_disabled("#n3")
    page.click("#prev")
    page.locator("#n3").fill("4.25")
    page.locator("#n3").press("Enter")
    page.locator("#n3").blur()
    assert page.is_enabled("#reset")
    page.click("#undo")
    assert page.is_disabled("#reset")
    point = page.locator("[data-plane='front'] circle[data-i='3']")
    point.scroll_into_view_if_needed()
    rect = point.bounding_box()
    x, y = rect["x"] + rect["width"] / 2, rect["y"] + rect["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 14, y - 12, steps=9)
    page.mouse.up()
    assert page.is_enabled("#reset")
    page.select_option("#plane", "profile")
    assert page.is_enabled("#undo")
    page.locator("#n4").fill("3.25")
    page.locator("#n4").blur()
    page.screenshot(path=target / ("changed.png" if wide else "changed-narrow.png"), full_page=True)
    with page.expect_download() as pending:
        page.click("#save")
    file = target / "hair-recipe.json"
    pending.value.save_as(file)
    cfg = json.loads(file.read_text(encoding="utf-8"))
    p = cfg["locks"][k]
    assert p[3][0] > path[3][0] and p[3][2] < path[3][2] and p[3][1] == path[3][1] and p[3][4] == 3.25, (
        p[3],
        path[3],
    )
    assert p[:3] == path[:3] and p[4:] == path[4:]
    page.click("#reset")
    page.select_option("#plane", "front")
    page.select_option("#comb", "zone")
    page.locator("#radius").fill("80")
    assert page.locator("#radiusValue").text_content() == "80"
    point = page.locator("[data-plane='front'] circle[data-i='3']")
    point.scroll_into_view_if_needed()
    rect = point.bounding_box()
    x, y = rect["x"] + rect["width"] / 2, rect["y"] + rect["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 7, y + 5, steps=6)
    page.mouse.up()
    with page.expect_download() as pending:
        page.click("#save")
    bundle = target / "bundle.json"
    pending.value.save_as(bundle)
    multi = json.loads(bundle.read_text(encoding="utf-8"))
    moved = [name for name, row in multi["locks"].items() if row != data["clumps"][name]["path"]]
    assert len(moved) >= 2 and k in moved, moved
    for name in moved:
        item = data["clumps"][name]
        assert item["zone"] == "fringe" and item["rank"] == "primary", name
        assert item["path"][0] == multi["locks"][name][0]
    page.click("#undo")
    assert page.locator("#changes").text_content().startswith("0 ")
    page.click("#none")
    page.locator("#design summary").click()
    page.select_option("#root", "temple")
    page.click("#newLock")
    assert page.locator("#parts").input_value() == "Lock1"
    assert page.locator("g[data-key=Lock1]").count() == 4
    page.select_option("#strandRank", "primary")
    page.select_option("#joints", "2")
    page.select_option("#strandDetail", "2")
    page.fill("#weave", "5")
    page.locator("#weave").blur()
    assert page.locator("[data-plane=front] [data-key=Lock1] .flow").get_attribute("d").count("M") == 3
    page.fill("#twist", "16")
    page.locator("#twist").blur()
    page.fill("#tone", "1.24")
    page.locator("#tone").blur()
    page.click("#mirror")
    assert page.locator("#parts").input_value() == "Lock2"
    assert page.locator("#twist").input_value() == "-16"
    page.select_option("#joints", "2")
    page.click("#fitViews")
    page.click("#copyLock")
    assert page.locator("#parts").input_value() == "Lock3"
    page.click("#removeLock")
    assert page.locator("g[data-key=Lock3]").count() == 0
    page.click("#undo")
    assert page.locator("#parts").input_value() == "Lock3"
    assert page.locator("g[data-key=Lock3]").count() == 4
    page.click("#undo")
    assert page.locator("#parts").input_value() == "Lock2"
    assert page.locator("g[data-key=Lock3]").count() == 0
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.screenshot(path=target / ("design.png" if wide else "design-narrow.png"), full_page=True)
    with page.expect_download() as pending:
        page.click("#save")
    file = target / "pair.json"
    pending.value.save_as(file)
    pair = json.loads(file.read_text(encoding="utf-8"))
    assert "Lock3" not in pair["locks"]
    for a, b in zip(pair["locks"]["Lock1"], pair["locks"]["Lock2"], strict=True):
        assert a[0] == -b[0] and a[1:] == b[1:]
    for name, turn in (("Lock1", 16), ("Lock2", -16)):
        style = pair["lock_style"][name]
        assert style["weave"] == 5
        assert style["turn"] == turn and style["tone"] == 1.24
        assert style["segments"] == style["detail"] == 2 and style["rank"] == "primary"
    for _ in range(9):
        page.click("#undo")
    assert page.locator("#changes").text_content().startswith("0 ")
    assert not failures, failures
    print(page.viewport_size, k, path[3], "->", p[3])


def run(folder, target):
    target.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM") or shutil.which("chromium"))
        for w, h in ((1400, 950), (400, 835)):
            page = browser.new_page(viewport=dict(width=w, height=h))
            page.set_default_timeout(30000)
            exercise(page, folder, target, w > 900)
            page.close()
        browser.close()


if __name__ == "__main__":
    run(*[Path(arg).resolve() for arg in sys.argv[1:]])
