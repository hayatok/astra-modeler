# SPDX-License-Identifier: GPL-3.0-or-later
"""Compose the local comparison from actual render files. Requires ImageMagick and Playwright."""

import argparse
import base64
import json
import os
import shutil
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from portrait_kit import REVIEW, VIEWER
from portrait_report import ART, EVIDENCE, ROOT, digest, read

PAGES = ROOT / "docs/v11"
TEMPLATE = Path(__file__).with_suffix(".html")


def display_copy(file, offset=None):
    # Only split the two-view sheet and encode previews. The comparison itself
    # always uses the PNGs, not these JPEGs.
    cmd = [shutil.which("magick") or "convert", "-limit", "thread", "1", str(file)]
    if offset is not None:
        cmd.extend(["-crop", f"887x887+{offset}+0", "+repage"])
    cmd.extend(["-alpha", "off", "-strip", "-sampling-factor", "4:4:4", "-quality", "93", "jpg:-"])
    data = subprocess.check_output(cmd)
    return "data:image/jpeg;base64," + base64.b64encode(data).decode("ascii")


def build(source):
    study = read(EVIDENCE / "study.json")
    people = {}
    for name, entry in study["subjects"].items():
        images = {}
        reference = ART / (name + ".png")
        assert entry["inputs"][reference.name] == digest(reference)
        images["art.front"] = display_copy(reference, 0)
        images["art.turn"] = display_copy(reference, 887)
        scores = {}
        for phase, row in entry["variants"].items():
            for key, frame in row["capture"]["frames"].items():
                path = source / phase / name / (key + ".png")
                assert digest(path) == frame["sha256"]
                images[phase + "." + key] = display_copy(path)
            dist = row["error_px"]
            scores[phase] = [
                dist["common"],
                dist["pupils"],
                *[row["ink"]["120"][region]["iou"] for region in ("eyes", "brows", "mouth")],
            ]
        m = entry["variants"]["base"]["measured"]
        x, y = entry["variants"]["base"]["capture"]["camera"]["offset"]
        left = round(x) - 268
        centre = round((m["chin"][1] + min(p[1] for key, p in m.items() if key.startswith("brow"))) / 2)
        bottom = max(m["lower.R"][1], m["lower.L"][1])
        boxes = dict(
            face=[left, centre - 239, 536, 478],
            eyes=[left, bottom - 188, 536, 218],
            mouth=[round(x) - 156, m["lip"][1] - 120, 312, 234],
        )
        people[name] = dict(images=images, boxes=boxes, scores=scores, oblique=[52, 195, 702, 642])
    content = json.dumps(people, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    REVIEW.write_text(
        TEMPLATE.read_text(encoding="utf-8").replace("__PORTRAITS__", content), encoding="utf-8"
    )
    print(REVIEW.name, REVIEW.stat().st_size, "bytes", flush=True)


def inspect():
    from playwright.sync_api import sync_playwright

    pages = {"/review.html": REVIEW.read_bytes(), "/ruri.html": VIEWER.read_bytes()}

    class Local(BaseHTTPRequestHandler):
        def do_GET(self):
            path = self.path.partition("?")[0]
            if path not in pages:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(pages[path])))
            self.end_headers()
            self.wfile.write(pages[path])

    with sync_playwright() as pw, ThreadingHTTPServer(("127.0.0.1", 0), Local) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}"
        browser = pw.chromium.launch(
            args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
            executable_path=os.getenv("CHROMIUM") or shutil.which("chromium"),
        )
        errors = []
        page = browser.new_page(viewport=dict(width=1500, height=1075))
        page.set_default_timeout(30000)
        page.on("pageerror", lambda e: errors.append(str(e)))

        page.goto(base + "/review.html")
        for w in (400, 1360):
            page.set_viewport_size(dict(width=w, height=835))
            for key in ("Ruri", "Hinata", "Sumire", "Shion"):
                page.click(f'[data-name="{key}"]')
                for view in ("turn", "side", "mood", "front"):
                    page.click(f'[data-view="{view}"]')
                    assert page.locator("#panels .base").count() == 3
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                    assert page.is_disabled("#condition") == (view in ("side", "mood"))
            for variant in ("fit", "eyes", "trace", "finish"):
                page.select_option("#condition", variant)
                assert page.locator("tr.current").count() == 1
                assert (
                    page.locator("tr.current th").inner_text()
                    == page.locator("#condition option:checked").inner_text()
                )
            for crop in ("full", "eyes", "mouth", "face"):
                page.click(f'[data-crop="{crop}"]')
            page.fill("#blend", "47")
            assert page.locator(".veil").last.evaluate("i=>i.style.opacity") == "0.47"
            assert not errors, errors
            print("REVIEW PASS", w, flush=True)
        page.set_viewport_size(dict(width=1500, height=1150))
        for plate in ("front", "default", "turn", "eyes"):
            page.goto(base + "/review.html?plate=" + plate)
            page.wait_for_selector("#print:visible")
            page.evaluate("Promise.all([...document.images].map(i=>i.decode()))")
            assert page.locator("#print img").count() == 12 and page.evaluate(
                "[...document.images].every(i=>i.naturalWidth==887 && i.naturalHeight==887)"
            )
            page.locator("#print").screenshot(path=PAGES / (plate + ".jpg"), type="jpeg", quality=96)
        assert not errors, errors
        page.goto(base + "/ruri.html")
        page.wait_for_selector('[data-frame="face"]:enabled')
        page.click('[data-frame="face"]')
        page.click('[data-view="35,0"]')
        page.wait_for_function('document.querySelector("#angle").textContent.includes("35°")')
        page.click("#play")
        page.wait_for_function('Number(document.querySelector("#time").value)>0')
        page.click("#play")
        assert not errors, errors
        print("RURI WEBGL PASS", flush=True)
        browser.close()
        server.shutdown()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument(
        "--verify", action="store_true", help="Run gallery tests and prepare the contact sheets"
    )
    args = parser.parse_args()
    build(args.source)
    if args.verify:
        inspect()
