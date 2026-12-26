# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline Playwright run on Lyra's lock picker, including the exact guide used by Fit."""

import argparse
import json
import shutil
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

cli = argparse.ArgumentParser()
cli.add_argument("page", type=Path)
cli.add_argument("out", type=Path)
cli.add_argument("--complete", action="store_true", help="Expect measurements for all seven selections")
args = cli.parse_args()
args.out.mkdir(parents=True, exist_ok=False)
root = Path(__file__).resolve().parents[2]
guide = json.loads((root / "astra_modeler/demo/fit/hair.json").read_text(encoding="utf-8"))
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=shutil.which("chromium"), headless=True)
    page = browser.new_page(viewport={"width": 1100, "height": 1010}, accept_downloads=True)
    errors = []
    calls = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda req: calls.append(req.url.split(":")[0]))
    page.set_content(args.page.read_text(encoding="utf-8"))

    def ui(k):
        return page.locator(f'#lockpicker [data-lp="{k}"]')

    expect(ui("save")).to_be_enabled()
    buttons = ui("labels").locator("button")

    def selection():
        return sum(1 << i for i in range(3) if buttons.nth(i).get_attribute("aria-pressed") == "true")

    assert selection() == 7 and ui("body").locator("tr").count() == 3
    assert "ボーン構成" in ui("body").inner_text()
    page.screenshot(path=args.out / "all.png", full_page=True)
    # Known points in the original 792 x 1024 projection. The crop uses the same margins as the picker.
    box = ui("surface").bounding_box()
    for x, y, remaining in [(300, 410, 7), (389, 347, 6), (353, 315, 4), (445, 334, 0)]:
        ui("surface").click(
            position={"x": (x - 210 + 0.5) * box["width"] / 351, "y": (y - 203 + 0.5) * box["height"] / 296}
        )
        assert selection() == remaining, (x, y, selection(), ui("piece").inner_text())
    assert ui("save").is_disabled() and ui("table").is_hidden()
    for code in range(1, 8):
        for i in range(3):
            if ((selection() ^ code) >> i) & 1:
                buttons.nth(i).click()
        assert selection() == code
        measured = code in (7, 4) or args.complete
        assert ui("table").is_visible() == measured
        if not measured:
            assert "未計測" in ui("msg").inner_text()
        elif code == 4:
            assert "6.37 px" in ui("table").inner_text()
            page.screenshot(path=args.out / "wispy.png", full_page=True)
        with page.expect_download(timeout=4000) as dl:
            ui("save").click()
        saved = args.out / (str(code) + ".json")
        dl.value.save_as(saved)
        values = [k for i, k in enumerate(guide["locks"]) if (code >> i) & 1]
        assert json.loads(saved.read_text(encoding="utf-8")) == dict(guide, locks=values)
    page.set_viewport_size({"width": 320, "height": 770})
    for i in range(3):
        buttons.nth(i).press("Space")
    assert ui("save").is_disabled() and selection() == 0
    ui("all").click()
    assert selection() == 7 and page.evaluate("document.documentElement.scrollWidth") <= 320
    page.screenshot(path=args.out / "narrow.png", full_page=True)
    assert not errors and set(calls) <= {"data", "blob"}, (errors, calls)
    browser.close()
    print("PASS offline lock selection, 7 guide downloads, keyboard, pointer, 320px")
