# SPDX-License-Identifier: GPL-3.0-or-later
"""Drive an actual paired portrait review, including a changed-image rejection."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]


def main(source, out):
    source, out = Path(source), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM") or shutil.which("chromium"))
        tab = browser.new_page(viewport={"width": 1320, "height": 1010})
        errors = []
        tab.on("pageerror", lambda exc: errors.append(str(exc)))
        fixtures = [source / "impression.html", *(source / "blind").glob("*.png")]
        paths = {"http://localhost/" + p.relative_to(source).as_posix(): p for p in fixtures}

        def local(req):
            if req.request.url not in paths:
                errors.append(req.request.url)
                req.abort()
            else:
                req.fulfill(path=paths[req.request.url])

        tab.route("**/*", local)
        tab.goto("http://localhost/impression.html")
        assert not errors, errors
        assert tab.locator("#reveal").is_hidden() and tab.locator("#show").is_disabled()
        assert tab.locator(".frame img").count() == 3
        assert tab.locator("figcaption").all_text_contents() == ["原画", "A", "B"]
        tab.screenshot(path=out / "desktop.png")
        for size in ("small", "detail", "normal"):
            tab.locator('[data-size="' + size + '"]').click()
            assert tab.locator("#images").get_attribute("class") == "gallery " + size
        front = tab.locator("figure:nth-child(2) img").get_attribute("src")
        tab.locator("#angle").click()
        assert tab.locator("figure:nth-child(2) img").get_attribute("src") != front
        tab.wait_for_function(
            "Array.from(document.images).every(img=>img.complete && img.naturalWidth>100)"
        )
        tab.locator("#angle").click()
        tab.set_viewport_size({"width": 375, "height": 820})
        tab.screenshot(path=out / "mobile.png")
        assert tab.evaluate("document.documentElement.scrollWidth<=375")
        for code, val in (("A", 3), ("B", 4)):
            for key in ("style", "identity", "expression", "appeal"):
                tab.locator(f'input[name="{code}-{key}"][value="{val}"]').check()
        assert tab.locator("#show").is_disabled()
        tab.locator("#reason").fill("操作テスト用の値。評価の集計には使わない。")
        tab.locator("#show").click()
        assert tab.locator("#reveal").is_visible() and tab.locator("#reason").is_disabled()
        assert tab.locator("#results table").count() == 2
        assert tab.evaluate("document.documentElement.scrollWidth<=375")
        with tab.expect_download() as d:
            tab.locator("#download").click()
        d.value.save_as(out / "test-only.json")
        browser.close()
        assert not errors, errors

    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "case"
        folder.mkdir()
        for p in (
            "closeup-drawing.png",
            "before-closeup-aligned.png",
            "closeup-aligned.png",
            "impression.json",
        ):
            shutil.copyfile(source / p, folder / p)
        shutil.copytree(source / "blind", folder / "blind")

        def command(path, success=False):
            result = subprocess.run(
                [sys.executable, "-S", ROOT / "astra_modeler" / "agent.py", "opinion", folder, path],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
            )
            assert (result.returncode == 0) == success, (result.stdout, result.stderr)
            if success:
                return json.loads(result.stdout)
            assert "Traceback" not in result.stderr

        ballot = out / "test-only.json"
        report = command(ballot, True)
        assert set(report["ratings"]) == {"before", "after"} and set(
            abs(v) for v in report["change"].values()
        ) == {1}
        command(folder / "blind" / "ballot.json")
        for value in (0, 6, True, 2.9, "A", None):
            changed = json.loads(ballot.read_text(encoding="utf-8"))
            changed["ratings"]["A"]["identity"] = value
            bad = folder / "bad.json"
            bad.write_text(json.dumps(changed), encoding="utf-8")
            command(bad)
        changed = json.loads(ballot.read_text(encoding="utf-8"))
        changed["review_id"] = "0000"
        bad.write_text(json.dumps(changed), encoding="utf-8")
        command(bad)
        (folder / "blind" / "B.png").write_bytes(b"changed")
        command(ballot)
    print("VISUAL BALLOT AND DESKTOP / MOBILE REVIEW PASS")


if __name__ == "__main__":
    main(*sys.argv[1:])
