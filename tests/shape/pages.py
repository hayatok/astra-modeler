# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise real pointer events, downloads and the after/before wipe in Chromium. No network."""

import argparse
import json
import shutil
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]


def author(page, folder, out):
    source = json.loads((ROOT / "examples/fit/lyra-eye-contours.json").read_text(encoding="utf-8"))
    page.set_content((folder / "index.html").read_text(encoding="utf-8"))
    expect(page.locator("#xy")).to_contain_text("face")
    page.select_option("#part", "eyes")
    page.select_option("#zoom", "2")

    def point(x, y):
        box = page.locator("#map").bounding_box()
        return box["x"] + box["width"] * (x + 0.5) / 792, box["y"] + box["height"] * (y + 0.5) / 1024

    def click(name):
        page.locator("#" + name).click()

    def roi(t):
        page.locator("#vp").evaluate("el=>el.scrollTo(410,540)")
        x, y, w, h = t["roi"]
        page.mouse.move(*point(x, y))
        page.mouse.down()
        page.mouse.move(*point(x + w - 1, y + h - 1), steps=4)
        page.mouse.up()
        click("polygon")

    roi(source["targets"][0])
    for p in [[306, 390], [344, 422], [306, 422], [344, 390]]:
        page.mouse.click(*point(*p))
    click("add")
    expect(page.locator("#notice")).to_contain_text("交差")
    click("undo")
    assert page.evaluate("current.polygon.length") == 3
    click("sample")
    page.mouse.click(*point(323, 405))
    expect(page.locator("#notice")).to_contain_text("併用")
    click("clear")

    for i, target in enumerate(source["targets"]):
        if i == 2:
            page.select_option("#piece", "openR")
        if i < 2:
            roi(target)
        else:
            expect(page.locator("#reuse")).to_be_visible()
            click("reuse")
            assert page.evaluate("current.box") == target["roi"]
            assert page.evaluate("current.polygon") == []
            assert page.evaluate("mode") == "polygon"
        for p in target["source"]["polygon"]:
            page.mouse.click(*point(*p))
        assert page.evaluate("current.polygon") == target["source"]["polygon"]
        if i == 3:
            page.screenshot(path=out / "tracing.png", full_page=True)
        click("add")
        expect(page.locator("#save")).to_be_enabled()
        expect(page.locator("#pairs")).to_have_attribute("data-alert", str(i % 2 == 0).lower())
    expect(page.locator("#pairs")).to_contain_text("虹彩と開口部がそろっています")
    page.select_option("#ref", "1")
    expect(page.locator("#reuse")).to_be_hidden()
    expect(page.locator("#pairs")).to_contain_text("front")
    page.select_option("#ref", "0")
    expect(page.locator("#pairs")).to_contain_text("虹彩と開口部がそろっています")

    with page.expect_download() as d:
        click("save")
    d.value.save_as(out / "guide.json")
    actual = json.loads((out / "guide.json").read_text(encoding="utf-8"))
    assert actual["part"] == "eyes" and list(actual["frames"]) == ["face"]
    assert len(actual["targets"]) == 4
    for a, b in zip(actual["targets"], source["targets"]):
        assert a["source"] == b["source"] and a["roi"] == b["roi"]
        assert a["goal"] == b["goal"] and a["role"] == "fit"
        assert (a["match"] if isinstance(a["match"], list) else [a["match"]]) == b["match"]
    print("Traced all four eye targets and verified the exact saved guide.")


def viewer(page, folder, out):
    data = json.loads((folder / "fit.json").read_text(encoding="utf-8"))
    assert data["solver"] == "shape"
    page.set_content((folder / "index.html").read_text(encoding="utf-8"))
    expect(page.locator("#wipe")).to_be_hidden()
    expect(page.locator("#changes")).to_contain_text("試し投影")
    choices = page.locator("#variants button")
    candidates = [(i, c) for i, c in enumerate(data["candidates"]) if c["eligible"]]
    i, choice = candidates[0]
    choices.nth(i).click()
    expect(page.locator("#wipe")).to_be_visible()
    assert page.locator("#changes tbody tr,#changes table > tr").count() == len(choice["changes"])
    expect(page.locator("#visibilityHelp")).to_contain_text("最も隠れる角度")
    expect(page.locator("#why")).to_contain_text("OpenCV 形状補正")
    page.locator("#compare").press("Home")
    assert "0%" in page.locator("#after").evaluate("el=>el.style.clipPath")
    page.locator("#compare").press("End")
    assert "100%" in page.locator("#after").evaluate("el=>el.style.clipPath")
    page.locator("#compare").press("Home")
    for _ in range(5):
        page.locator("#compare").press("PageUp")
    assert page.locator("#compare").input_value() == "50"
    page.locator("#strip").scroll_into_view_if_needed()
    strip = page.locator("#strip").bounding_box()
    x, y = strip["x"], strip["y"] + strip["height"] / 2
    page.mouse.move(x + strip["width"] / 2, y)
    page.mouse.down()
    page.mouse.move(x + strip["width"] * 0.74, y, steps=4)
    page.mouse.up()
    assert abs(int(page.locator("#compare").input_value()) - 74) <= 1
    for v in ["before", "after"]:
        page.locator("#" + v + " img").evaluate("el=>el.decode()")
    page.screenshot(path=out / "shape.png", full_page=True)
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
    page.screenshot(path=out / "narrow.png", full_page=True)
    choices.first.click()
    expect(page.locator("#wipe")).to_be_hidden()
    print("Shape report controls, switch, worst angle and small-screen layout passed.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["author", "viewer"])
    p.add_argument("folder", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    a.out.mkdir(parents=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"), headless=True)
        app = browser.new_page(viewport={"width": 1400, "height": 1050}, accept_downloads=True)
        errors = []
        app.on("pageerror", lambda err: errors.append(str(err)))
        app.route("http**://**/*", lambda route: route.abort())
        (author if a.action == "author" else viewer)(app, a.folder, a.out)
        assert not errors, errors
        browser.close()
