# SPDX-License-Identifier: GPL-3.0-or-later
"""Try the offline hair study at phone and desktop widths. Verify every recipe."""

import json
import os
import shutil
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


def ready(page):
    page.wait_for_function("Array.from(document.images).every(img=>img.complete && img.naturalWidth>0)")
    assert page.evaluate("document.body.scrollWidth<=innerWidth")


def page_test(page, source, directory, results, links, thorough, colour):
    page.set_content(source.read_text(encoding="utf-8"))
    size = str(page.viewport_size["width"])
    ready(page)
    assert page.locator("#links").is_visible() is links
    if links:
        for link in page.locator("#links a").all():
            assert (source.parent / link.get_attribute("href")).is_file()
    if not thorough:
        page.screenshot(path=results / (size + ".png"), full_page=True)
        return
    for name, n in (("model", 73), ("layer", 44), ("mass", 13)):
        page.click(f'button[data-step="{name}"]')
        for side in ("front", "side", "back"):
            page.click(f'button[data-side="{side}"]')
            for key in ("body", "head"):
                page.select_option("#range", key)
                ready(page)
                assert str(n) + "束" in page.locator("#stageTitle").text_content()
                assert page.locator("#slider input").is_disabled() == (name == "mass")
        if name == "layer":
            page.locator("#slider input").fill("48")
            assert page.locator("#divider").is_visible()
            page.screenshot(path=results / (size + "-mix.png"), full_page=True)
        with page.expect_download() as pending:
            page.click("#save")
        download = pending.value
        path = results / download.suggested_filename
        download.save_as(path)
        exported = json.loads(path.read_text(encoding="utf-8"))
        assert exported == json.loads((directory / name / "recipe.json").read_text(encoding="utf-8"))
    views = set()
    for panel in ("back", "turn", "boot", "hand", "chest", "portrait"):
        page.select_option("#patch", panel)
        ready(page)
        actual = page.evaluate("""["bare","coloured"].map(id=> {
          const img=document.getElementById(id);
          return [img.naturalWidth,img.naturalHeight,img.src.length,img.src.slice(-120)];
        })""")
        assert actual[0][:2] == actual[1][:2] and actual[0] != actual[1]
        views.add(tuple(actual[1]))
    assert len(views) == 6
    with page.expect_download() as pending:
        page.click("#paintSave")
    file = results / pending.value.suggested_filename
    pending.value.save_as(file)
    assert json.loads(file.read_bytes()) == json.loads((colour / "model/recipe.json").read_bytes())
    for mode in ("flow", "still", "motion"):
        page.select_option("#pose", mode)
        ready(page)
    for angle in ("profile", "reverse", "face", "quarter"):
        page.select_option("#angle", angle)
        ready(page)
        for tag, base in [("#was", "before"), ("#is", "after")]:
            if angle == "profile":
                assert not page.locator(tag).text_content()
                continue
            key = {"face": "0", "quarter": "35", "reverse": "-35"}[angle]
            found = json.loads((directory / base / "audit.json").read_text(encoding="utf-8"))
            right = found["poses"]["current"]["hair"]["iris_covered"][key]["R"]["fraction"]
            assert page.locator(tag).text_content() == f"{100 * right:.2f}%"
    page.click('[data-side="front"]')
    page.click('[data-step="model"]')
    ready(page)
    page.screenshot(path=results / (size + ".png"), full_page=True)


def run(source, directory, results, colour):
    results.mkdir()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM") or shutil.which("chromium"))
        failures = []
        for w, h in ((1360, 916), (395, 850), (320, 690), (768, 905), (995, 824)):
            page = browser.new_page(viewport={"width": w, "height": h}, offline=True)
            page.set_default_timeout(90000)
            page.on("pageerror", lambda e: failures.append(str(e)))
            page.on(
                "request",
                lambda r: failures.append(r.url) if r.url.startswith(("http:", "https:")) else None,
            )
            page_test(
                page, source, directory, results, source.name == "index.html", w in (1360, 395), colour
            )
            assert not failures, failures
            print("Width", w, "passed", flush=True)
            page.close()
        print("HAIR STUDY PASS", browser.version)
        browser.close()


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
