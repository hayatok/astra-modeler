# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional Chromium test of the authoring flow on the Lyra face, front crops."""

import json
import shutil
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

editor, out = map(Path, sys.argv[1:])
out.mkdir()
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=shutil.which("chromium"), headless=True)
    page = browser.new_page(viewport={"width": 1300, "height": 980}, accept_downloads=True)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_content((editor / "index.html").read_text(encoding="utf-8"))
    expect(page.locator("#xy")).to_contain_text("face")
    assert "face" in page.locator("#xy").inner_text()

    def click(name):
        page.locator("#" + name).click()

    def point(x, y):
        rect = page.locator("#map").bounding_box()
        return rect["x"] + rect["width"] * x / 792, rect["y"] + rect["height"] * y / 1024

    def drag(a, b):
        page.mouse.move(*point(*a))
        page.mouse.down()
        page.mouse.move(*point(*b), steps=5)
        page.mouse.up()

    drag((296, 256), (474, 445))
    assert page.locator("#sample").get_attribute("aria-pressed") == "true"
    for x, y in [(324, 281), (379, 358), (392, 272), (355, 393)]:
        page.mouse.click(*point(x, y))
    click("ignore")
    drag((300, 345), (340, 415))
    click("fg")
    drag((380, 301), (383, 342))
    click("bg")
    drag((422, 371), (433, 403))
    assert page.evaluate("current.fg.length>=5&&current.bg.length>=5")
    page.screenshot(path=out / "author.png", full_page=True)
    click("add")
    assert page.locator("#save").is_enabled()
    page.select_option("#ref", "1")
    expect(page.locator("#xy")).to_contain_text("front")
    with page.expect_download() as d:
        click("save")
    d.value.save_as(out / "drawn.json")
    payload = json.loads((out / "drawn.json").read_text())
    assert list(payload["frames"]) == ["face"] and payload["targets"][0]["source"]["grabcut"]["background"]
    assert not errors, errors
    print("Calibrated crops, palette samples, exclusions, GrabCut seeds and JSON export passed")
    browser.close()
