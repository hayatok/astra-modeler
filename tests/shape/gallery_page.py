# SPDX-License-Identifier: GPL-3.0-or-later
"""Review gallery checks using actual Chromium. No data should leave the page."""

import argparse
import shutil
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def check(src, output):
    output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"), headless=True)
        p = browser.new_page(viewport={"width": 1312, "height": 885}, offline=True)
        errors = []
        p.on("pageerror", lambda exc: errors.append(str(exc)))
        p.on("request", lambda r: errors.append(r.url) if r.url.startswith("http") else None)
        content = src.read_text(encoding="utf-8")
        p.set_content(content, timeout=90000)

        def shot(name):
            p.evaluate("Promise.all(Array.from(document.images,im=>im.decode()))")
            assert p.evaluate("Array.from(document.images).every(im=>im.naturalWidth===640)")
            assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
            assert not errors, errors
            p.screenshot(path=output / (name + ".png"), full_page=True)

        p.set_default_timeout(20000)
        expect(p.locator("#goal img")).to_be_visible()
        assert p.locator("#which option").count() in (2, 8, 48)
        assert p.locator("#which").input_value() == "0"
        expect(p.locator("#reveal")).not_to_be_visible()
        shot("blind")
        pos = p.locator("#left .window").bounding_box()
        before = p.locator("#goal img").evaluate("e=>e.style.transform")
        x, y = pos["x"] + 72, pos["y"] + 54
        p.mouse.move(x, y)
        p.mouse.down()
        p.mouse.move(x + 16, y + 17, steps=5)
        p.mouse.up()
        after = p.locator("#goal img").evaluate("e=>e.style.transform")
        assert before != after == p.locator("#right img").first.evaluate("e=>e.style.transform")
        p.click("#reset")
        assert before == p.locator("#goal img").evaluate("e=>e.style.transform")
        p.click("#angles button:nth-child(3)")
        p.click("#wipe")
        expect(p.locator("#stripe")).to_be_visible()
        p.locator("#cut").press("End")
        assert p.locator("#triptych").evaluate('e=>e.style.getPropertyValue("--cut")') == "100%"
        p.locator("#cut").press("Home")
        p.click("#wipe")
        p.click('button[data-choice="0"]')
        expect(p.locator("#choice")).to_contain_text("A")
        expect(p.locator("#reveal")).to_be_visible()
        shot("answer")
        p.click("#advance")
        p.click("#angles button:nth-child(2)")
        p.set_viewport_size({"width": 375, "height": 811})
        shot("phone")
        p.click("#scale button:first-child")
        p.click("#wipe")
        p.click("#skip")
        expect(p.locator("#choice")).to_contain_text("選択なし")
        p.click("#back")
        expect(p.locator("#choice")).to_contain_text("A")
        p.click("summary")
        expect(p.locator("#answers")).to_contain_text("1 件")
        shot("phone-answers")
        p.reload()
        p.set_content(content, timeout=90000)
        expect(p.locator("#reveal")).not_to_be_visible()
        expect(p.locator("#answers")).to_have_text("")
        assert not errors, errors
        browser.close()
        print("Gallery ready", src)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    a = parser.parse_args()
    check(a.source, a.out)
