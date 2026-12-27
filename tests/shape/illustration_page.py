# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify that contour layers remain registered at desktop and phone widths."""

import argparse
import shutil
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def check(src, out):
    out.mkdir(parents=True, exist_ok=True)
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"), headless=True)
        p = browser.new_page(viewport={"width": 1360, "height": 900}, offline=True)
        p.on("pageerror", lambda err: errors.append(str(err)))
        p.on("request", lambda r: errors.append(r.url) if r.url.startswith("http") else None)
        p.set_content(src.read_text(encoding="utf-8"), timeout=90000)
        p.set_default_timeout(30000)

        def snap(name):
            p.evaluate("Promise.all(Array.from(document.images,i=>i.decode()))")
            assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
            assert p.locator("#after img").evaluate("i=>i.naturalWidth===1024")
            if name:
                p.screenshot(path=out / (name + ".png"), full_page=True)
            assert not errors, errors

        def aligned():
            b = p.locator("#before img").bounding_box()
            a = p.locator("#repeated img").bounding_box()
            assert all(abs(a[k] - b[k]) < 0.5 for k in a)
            c = p.locator("#after img").bounding_box()
            assert abs(c["width"] - b["width"]) <= 1 and abs(c["y"] - b["y"]) <= 1

        snap("main")
        p.click("#lines")
        p.click("#wipe")
        expect(p.locator("#legend")).to_be_visible()
        expect(p.locator("#stripe")).to_be_visible()
        count = p.locator("#examples button").count()
        for k in range(count):
            p.locator("#examples button").nth(k).click()
            assert p.locator("#rows tr").count() in (2, 4)
            expect(p.locator("#after svg .model")).to_be_visible()
            flagged = p.locator("#rows .worse").count()
            assert p.locator("#alert").is_visible() == bool(flagged)
            assert p.locator("#criteria").inner_text()
            snap(f"outline{k}")
            aligned()
        p.click("#angles button:nth-child(2)")
        p.click("#vers button:nth-child(2)")
        expect(p.locator("#lines")).to_be_disabled()
        expect(p.locator("#legend")).to_be_hidden()
        expect(p.locator("#lhs")).to_contain_text("原型")
        p.locator("#cut").press("End")
        assert p.locator("#images").evaluate('e=>e.style.getPropertyValue("--pos")') == "100%"
        p.click("#zoom")
        snap("turn")
        aligned()
        p.set_viewport_size({"width": 375, "height": 790})
        p.click("#angles button:first-child")
        expect(p.locator("#lines")).to_be_enabled()
        expect(p.locator("#legend")).to_be_visible()
        p.click("#zoom")
        snap("phone")
        aligned()
        p.click("#wipe")
        p.click("#lines")
        p.click("#angles button:nth-child(3)")
        expect(p.locator("#stripe")).to_be_hidden()
        snap("phone-turn")
        print("Real reference page ready", count, src)
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    check(args.source, args.out)
