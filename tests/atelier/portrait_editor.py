# SPDX-License-Identifier: GPL-3.0-or-later
"""Check offline portrait editing with an actual --study-face output. Requires Playwright."""

import json
import os
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from board import ROOT, editor, output, pointer
from playwright.sync_api import sync_playwright


def test(page, study, temp):
    art = ROOT / "examples/portraits/Sumire.png"
    reference = json.loads((study / "guide.json").read_text(encoding="utf-8"))
    cell = reference["portrait"]
    page.route("http://localhost/face-guide.html", lambda r: r.fulfill(path=study / "face-guide.html"))
    page.route(
        "http://localhost/guide.html", lambda r: r.fulfill(path=ROOT / "astra_modeler/atelier/guide.html")
    )
    page.goto("http://localhost/face-guide.html")
    page.set_input_files("#image", art)
    page.wait_for_selector("#recalibrate:visible")
    assert page.is_checked("#projected")
    assert output(page, "#download", temp / "initial.json") == reference
    page.click("[data-group=detail]")
    page.click("[data-lens=R]")
    key = "upperIn.R"
    assert key in cell["sampled"]
    el = page.locator('[id="set-' + key + '"]')
    assert el.get_attribute("aria-pressed") == "true"
    page.keyboard.press("ArrowUp")
    edited = output(page, "#download", temp / "changed.json")["portrait"]
    x, y = cell["marks"][key]
    assert edited["marks"][key] == [x, y - 1] and key not in edited["sampled"]
    page.click("#discard")
    clean = output(page, "#download", temp / "manual.json")["portrait"]
    assert not clean["sampled"] and clean["check"] == cell["check"]
    assert set(clean["marks"]) == set(cell["marks"]) - set(edited["sampled"])
    page.click("#undo")
    page.click("#undo")
    assert output(page, "#download", temp / "undo.json") == reference
    page.click("[data-lens=lip]")
    pointer(page, 0.5, 0.5)
    lip = output(page, "#download", temp / "lip.json")["portrait"]["marks"]["lip"]
    assert 442 <= lip[0] <= 456 and 620 <= lip[1] <= 631, lip
    page.click("#undo")
    page.uncheck("#projected")
    page.click("[data-lens=L]")
    page.click('[id="set-upper.L"]')
    pointer(page, 0.5, 0.5)
    pt = output(page, "#download", temp / "left.json")["portrait"]["marks"]["upper.L"]
    assert 565 <= pt[0] <= 586 and 410 <= pt[1] <= 438, pt
    page.goto("http://localhost/guide.html")
    page.set_input_files("#image", art)
    page.wait_for_selector("canvas:visible")
    page.set_input_files("#resume", study / "guide.json")
    page.wait_for_selector("#recalibrate:visible")
    assert output(page, "#download", temp / "resume.json") == reference
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    print("OFFLINE PORTRAIT EDITOR PASS", page.viewport_size, flush=True)


def main(study):
    with sync_playwright() as pw, TemporaryDirectory() as folder:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM") or shutil.which("chromium"))
        for width, height in ((400, 820), (1360, 960)):
            page = browser.new_page(viewport=dict(width=width, height=height))
            page.set_default_timeout(8000)
            errors = []
            page.on("pageerror", lambda err: errors.append(str(err)))
            try:
                test(page, study, Path(folder))
                editor(page, Path(folder))
            finally:
                assert not errors, errors
                page.close()
        browser.close()


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
