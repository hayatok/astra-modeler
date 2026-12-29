# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the self-contained GLB viewer in an offline WebGL2 browser.

Usage: python tests/atelier/player.py path/to/Atelier/model fresh-test-output
Set CHROMIUM to the preferred test binary. Use an animated example with hair.
"""

import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def capture(page, output, label):
    png = page.screenshot(path=output / (label + ".png"))
    return hashlib.sha256(png).hexdigest()


def save(page, selector, path):
    with page.expect_download(timeout=90000) as dl:
        page.click(selector)
    dl.value.save_as(path)


def check(runtime, source, output):
    browser = runtime.chromium.launch(
        executable_path=os.getenv("CHROMIUM") or shutil.which("chromium"),
        # WebGL2 still uses SwiftShader. Rasterize the separate SVG editor in
        # software so it does not contend with its opener for the same GPU queue.
        args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--disable-gpu-rasterization"],
    )
    errors = []
    context = browser.new_context(offline=True, viewport={"width": 1240, "height": 846})
    context.set_default_timeout(90000)
    context.on(
        "request", lambda req: errors.append(req.url) if req.url.startswith(("https:", "http:")) else None
    )

    def listen(page):
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda msg: errors.append(msg.text[:250]) if msg.type == "error" else None)

    context.on("page", listen)
    page = context.new_page()
    page.set_content((source / "model.html").read_text(encoding="utf-8"))
    assert not page.locator("#problem").is_visible(), page.locator("#problem").inner_text()
    page.locator("#model[data-ready=yes]").wait_for()
    initial = capture(page, output, "full")
    save(page, "#save", output / "test.glb")
    assert (output / "test.glb").read_bytes() == (source / "model.glb").read_bytes()
    page.click('[data-view="0,0"]')
    page.click('[data-frame="face"]')
    front = capture(page, output, "portrait")
    assert initial != front
    # Click the visible forehead hair, retrieve a real ID from the GPU
    # and follow it back to that clump in the embedded editor.
    canvas = page.locator("#model")
    box = canvas.bounding_box()
    for fraction in (0.28, 0.25, 0.32, 0.345, 0.37, 0.20):
        canvas.click(position=dict(x=box["width"] * 0.49, y=box["height"] * fraction))
        if page.locator("#jump").is_visible():
            break
    assert page.locator("#jump").is_visible()
    selected = page.locator("#choice option:checked").text_content().split(".")[1]
    capture(page, output, "pick")
    with context.expect_page() as result:
        page.click("#jump")
    editor = result.value
    editor.bring_to_front()
    editor.wait_for_load_state()
    editor.locator("#parts").wait_for()
    assert editor.locator("#parts").input_value() == selected
    assert editor.locator("[data-plane]").count() == 4
    assert editor.locator("a[download='hair.svg']").count() == 1
    capture(editor, output, "guide")
    save(editor, "#save", output / "recipe.json")
    assert json.loads((output / "recipe.json").read_text(encoding="utf-8")) == json.loads(
        (source / "recipe.json").read_text(encoding="utf-8")
    )
    editor.close()
    page.bring_to_front()
    page.click("#home")
    page.click('[data-frame="face"]')
    assert page.locator("#choice").input_value() == "0"
    page.locator("#time").fill("1.2")
    assert "1.20" in page.locator("#elapsed").inner_text()
    wave = capture(page, output, "wave")
    assert wave not in (initial, front)
    page.locator("#blend input").first.fill("100")
    blink = capture(page, output, "blink")
    assert blink != wave
    page.locator("#blend input").nth(1).fill("100")
    page.locator("#blend input").nth(2).fill("77")
    assert page.locator("#blend input").nth(1).input_value() == "0"
    page.click("#turn")
    expect(page.locator("#angle")).not_to_have_text("0° / 0°", timeout=30000)
    page.click("#turn")
    page.click("#play")
    expect(page.locator("#time")).not_to_have_value("1.2", timeout=30000)
    page.click("#play")
    save(page, "#shot", output / "direct.png")
    assert (output / "direct.png").stat().st_size > 2000
    page.set_viewport_size(dict(width=392, height=860))
    page.click("#home")
    page.click('[data-frame="hair"]')
    page.click('[data-view="180,0"]')
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    capture(page, output, "mobile")
    page.locator("#shadow").check()
    assert page.locator("#angle").text_content() == "-180° / 0°"
    assert not errors, errors
    print("ATELIER PLAYER PASS", source.name, selected, browser.version, flush=True)
    context.close()
    browser.close()


if __name__ == "__main__":
    source, output = map(Path, sys.argv[1:])
    output.mkdir()
    with sync_playwright() as runtime:
        check(runtime, source, output)
