# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise real static guide and review boards locally with Playwright (optional test dependency)."""

import json
import os
import shutil
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]


def coords(page, u, v):
    page.locator("canvas").scroll_into_view_if_needed()
    rect = page.locator("canvas").bounding_box()
    assert rect and 0 < rect["width"] <= page.viewport_size["width"]
    return rect["x"] + rect["width"] * u, rect["y"] + rect["height"] * v


def pointer(page, u, v):
    page.mouse.click(*coords(page, u, v))


def drag(page, u, v, s, t):
    page.mouse.move(*coords(page, u, v))
    page.mouse.down()
    page.mouse.move(*coords(page, s, t), steps=6)
    page.mouse.up()


def output(page, sel, file):
    with page.expect_download() as pending:
        page.click(sel)
    pending.value.save_as(file)
    return json.loads(file.read_text(encoding="utf-8"))


def editor(page, target):
    page.goto("http://localhost/guide.html")
    page.set_input_files("#image", ROOT / "examples/atelier/Nagi.png")
    page.locator("canvas").wait_for(state="visible")
    drag(page, 0.001, 0.001, 0.233, 0.999)
    assert page.get_attribute("#set-axis", "aria-pressed") == "true"
    pointer(page, 0.51, 0.33)
    pointer(page, 0.45, 0.042)
    pointer(page, 0.52, 0.968)
    assert page.is_enabled("#download")
    pointer(page, 0.56, 0.116)
    page.click("#set-ankle")
    pointer(page, 0.695, 0.853)
    page.click("#undo")
    data = output(page, "#download", target / "drawn.json")
    assert data["format"] == "astra-measure-1" and set(data["views"]) == {"front"}
    assert set(data["views"]["front"]["marks"]) == {"eye"}
    assert abs(data["views"]["front"]["marks"]["eye"][1] - 118) < 4
    file = ROOT / "examples/atelier/nagi-guide.json"
    page.set_input_files("#resume", file)
    page.locator("#set-wrist.done").wait_for()
    page.click("button[data-view=back]")
    assert page.locator("#set-eye").count() == 0
    doc = output(page, "#download", target / "resaved.json")
    src = json.loads(file.read_text())
    for name, item in src["views"].items():
        assert {**item, "marks": item.get("marks", {})} == doc["views"][name]
    page.click("#clear")
    assert page.is_enabled("#download")
    page.click("button[data-view=front]")
    page.click("#clear")
    assert not page.is_enabled("#download")
    page.click("#undo")
    assert page.is_enabled("#download")
    print("Checked guide, undo, copy & crop", page.viewport_size)

    # A portrait can be the only crop, even when it is landscape.
    page.set_input_files("#resume", target / "drawn.json")
    page.click("#clear")
    page.click("[data-view=portrait]")
    drag(page, 0.653, 0.20, 0.998, 0.555)
    assert page.get_attribute("#set-chin", "aria-pressed") == "true"
    for u, v in [(0.52, 0.86), (0.48, 0.58), (0.41, 0.47), (0.54, 0.43), (0.30, 0.47)]:
        pointer(page, u, v)
    assert not page.is_enabled("#download")
    pointer(page, 0.66, 0.38)
    assert page.is_enabled("#download")
    page.click('[id="set-pupil.L"]')
    pointer(page, 0.60, 0.42)
    page.check("#look")
    assert not page.is_enabled("#download")
    page.click('[id="set-rim.L"]')
    pointer(page, 0.632, 0.415)
    page.fill("#yaw", "9")
    page.locator("#yaw").blur()
    marks = output(page, "#download", target / "face.json")
    assert not marks["views"] and marks["portrait"]["yaw"] == 9
    assert marks["portrait"]["check"] == ["pupil.L"] and marks["portrait"]["gaze"] == "fit"
    page.click('[id="set-pupil.L"]')
    page.click("#del")
    assert output(page, "#download", target / "deleted.json")["portrait"]["check"] == []
    page.click("#undo")
    page.click("#set-crop")
    drag(page, 0.656, 0.21, 0.998, 0.558)
    assert output(page, "#download", target / "recrop.json")["portrait"]["check"] == ["pupil.L"]
    marks["portrait"]["camera"] = dict(yaw=4, pitch=0, roll=-5, scale=3, offset=[275, 175])
    marks["portrait"]["adjust"] = ["eyes", "jaw"]
    filled = target / "calibrated.json"
    filled.write_text(json.dumps(marks))
    page.set_input_files("#resume", filled)
    page.locator("#recalibrate").wait_for(state="visible")
    assert page.is_disabled("#yaw")
    assert output(page, "#download", target / "copy.json") == marks
    page.click("#recalibrate")
    assert page.is_enabled("#yaw")
    assert "camera" not in output(page, "#download", target / "open.json")["portrait"]
    print("Checked portrait measurements, reserve, lens and recrop")


def board(page, folder, target):
    page.goto("http://localhost/index.html")
    page.locator("main img[alt=front]").click()
    page.locator("dialog").wait_for()
    page.check("#mirror")
    page.locator("#radius").fill("60")
    width = page.locator("main img[alt=front]").evaluate("n=>n.naturalWidth")
    assert width > 0
    drag(page, 0.396, 0.708, 0.396 - 6 / 458, 0.708)
    page.click("#close")
    page.locator("main img[alt=portrait]").click()
    pointer(page, 0.598, 0.465)
    pointer(page, 0.632, 0.461)
    page.click("#undo")
    result = output(page, "#export", target / "pins.json")
    assert len(result["pins"]) == 2 and result["pins"][0]["mirror"] and "radius" not in result["pins"][1]
    assert abs(result["pins"][0]["move"][0] + 6 * width / 458) <= 1.5
    assert result["pins"][0]["radius"] == 60
    page.keyboard.press("Escape")
    if page.locator("article section input").count():
        page.locator("article section input").first.fill("67")
        assert page.locator("article img.over").first.evaluate("node=>node.style.opacity") == "0.67"
    if page.locator("section.closeup").count():
        section = page.locator("section.closeup")
        section.locator("input[type=range]").fill("32")
        assert section.locator(".over").evaluate("node=>node.style.opacity") == "0.32"
        section.locator("input[type=checkbox]").check()
        assert section.locator("svg circle").count() >= 12 and section.locator("svg").is_visible()
        assert section.locator(".wipe img").first.evaluate("n=>n.naturalWidth > 0")
        print("Checked portrait alignment, holdouts and projection overlay")
    if (folder / "revision.json").exists():
        changes = json.loads((folder / "revision.json").read_text())
        rows = page.locator(".revisions section")
        assert rows.count() == len(changes["pairs"]) > 0
        for i, item in enumerate(changes["pairs"]):
            row = rows.nth(i)
            row.locator("input").fill("63")
            assert row.locator("img.over").evaluate("n=>n.style.clipPath") == "inset(0px 37% 0px 0px)"
            for src in (item["before"], item["after"]):
                assert row.locator(f'img[src="{src}"]').evaluate("n=>n.naturalWidth > 0")
            box = row.bounding_box()
            assert box and box["x"] >= 0 and box["x"] + box["width"] <= page.viewport_size["width"]
        print("Checked revision snapshots, all comparison sliders and both image sources")
    print("Checked board, click, drag, undo, overlay", result["pins"])


def run(folder, target):
    target.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM") or shutil.which("chromium"))
        errors = []
        for width, height in ((400, 820), (1360, 960)):
            page = browser.new_page(viewport=dict(width=width, height=height))
            page.set_default_timeout(90000)
            page.on("pageerror", lambda err: errors.append(str(err)))

            def route(fixture):
                url = fixture.request.url
                name = url.removeprefix("http://localhost/")
                if name == "guide.html":
                    fixture.fulfill(path=ROOT / "astra_modeler/atelier/guide.html")
                elif name == "index.html" or ("/" not in name and name.endswith(".png")):
                    fixture.fulfill(path=folder / name)
                else:
                    errors.append(url)
                    fixture.abort()

            page.route("**/*", route)
            editor(page, target)
            board(page, folder, target)
            assert not errors, errors
            page.close()
        browser.close()


if __name__ == "__main__":
    run(*[Path(arg).resolve() for arg in sys.argv[1:]])
