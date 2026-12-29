# SPDX-License-Identifier: GPL-3.0-or-later
"""Navigate the generated comparison gallery with networking disabled."""

import json
import os
import shutil
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


def ready(page):
    page.wait_for_function("()=>Array.from(document.images).every(i=>i.complete&&i.naturalWidth>0)")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")


def shot(page, output, name):
    ready(page)
    page.screenshot(path=output / (name + ".png"), full_page=True)


def preference(page, folder, *, direct=False):
    dialog = page.locator("dialog#preference")
    if not direct:
        page.get_by_role("button", name="好みで比べる", exact=True).click()
    assert dialog.is_visible() and not page.locator("#page").is_visible()
    picks = ("左が好み", "右が好み", "同程度", "保留") * 3
    codes = ("left", "right", "same", "skip") * 3
    assert dialog.get_by_role("button", name="1つ戻る").is_disabled()
    for i, pick in enumerate(picks):
        assert f"{i + 1} / 12" in dialog.locator("footer").inner_text()
        assert "0.9" not in dialog.inner_text() and "0.10" not in dialog.inner_text()
        assert dialog.locator("#choices img").count() == 2
        assert not dialog.evaluate("d=>d.scrollWidth>d.clientWidth+1")
        if i == 0:
            dialog.locator("#choiceViews button").nth(1).click()
            ready(page)
            shot(page, folder, "vote" + ("-mobile" if direct else ""))
        if i == 1:
            dialog.get_by_role("button", name="1つ戻る", exact=True).click()
            dialog.get_by_role("button", name=picks[0], exact=True).click()
        dialog.get_by_role("button", name=pick, exact=True).click()
    with page.expect_download() as response:
        dialog.get_by_role("button", name="回答を保存", exact=True).click()
    data = json.loads(response.value.path().read_text(encoding="utf-8"))
    assert data["format"] == "astra-preference-1"
    records = data["votes"]
    assert [r["choice"] for r in records] == list(codes)
    assert {r["topic"] for r in records} == {"face", "body", "hair"}
    for row in records:
        assert {row["left"], row["right"]} == {"matched", "model"} and row["views"]
        choice = row["choice"]
        assert row["result"] == row.get(choice, choice)
    for i, key in enumerate(("face", "body", "hair")):
        part = [r for r in records if r["topic"] == key]
        assert len(part) == 4 and {r["name"] for r in part} == {"Nagi", "Rei", "Sora", "Yura"}
        assert sum(r["left"] == "model" for r in part) == 2
        counts = dialog.locator("tbody tr").nth(i).locator("td").all_text_contents()
        assert list(map(int, counts)) == [
            sum(r["result"] == k for r in part) for k in ("matched", "model", "same", "skip")
        ]
    dialog.get_by_role("button", name="もう一度", exact=True).click()
    assert dialog.locator("footer").inner_text().find("1 / 12") >= 0
    page.keyboard.press("Escape")
    dialog.wait_for(state="hidden")
    page.wait_for_function("()=>document.querySelector('#page').getBoundingClientRect().width>0")
    assert page.locator("#page").is_visible()


def check(source, output, study=None):
    output.mkdir()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path=os.environ.get("CHROMIUM") or shutil.which("chromium")
        )
        ctx = browser.new_context(offline=True, viewport={"width": 1344, "height": 900})
        ctx.set_default_timeout(90000)
        failures = []
        ctx.on("request", lambda r: failures.append(r.url[:88]) if r.url.startswith("http") else None)
        page = ctx.new_page()
        page.on("pageerror", lambda e: failures.append(str(e)))
        page.on("console", lambda msg: failures.append(msg.text[:120]) if msg.type == "error" else None)
        page.set_content(source.read_text(encoding="utf-8"))
        assert page.locator("#roster button").count() == 5

        def choose(item):
            page.get_by_role("button", name=item, exact=True).click()
            ready(page)

        def subject(name):
            page.locator(f'#roster [data-name="{name}"]').click()
            ready(page)
            if source.name == "index.html":
                assert page.locator("#kit a").count() == 4
                for link in page.locator("#kit a").all():
                    filename = link.get_attribute("href")
                    assert (source.parent / filename).is_file()
            else:
                assert page.locator("#kit a").count() == 0

        def recipe(name, key="model"):
            with page.expect_download() as response:
                page.locator("#saveRecipe").click()
            result = response.value
            assert result.suggested_filename == f"{name}-{key}.json"
            blob = result.path().read_bytes()
            cfg = json.loads(blob)
            assert cfg["name"] == name and cfg["format"] == "astra-atelier-1"
            if source.name == "index.html":
                rel = {
                    "portrait": "portrait-recipe.json",
                    "model": "recipe.json",
                    "revision": "finish/recipe.json",
                }[key]
                assert blob == (source.parent / name / rel).read_bytes()
                expected = source.parent / name
                if key == "revision":
                    expected /= "finish"
                for link in page.locator("#kit a").all():
                    file = source.parent / link.get_attribute("href")
                    assert file.parent == expected and file.is_file()
            elif study is not None:
                stage = {"portrait": "portrait-after", "model": "model", "revision": "finish"}[key]
                assert blob == (study / name / stage / "recipe.json").read_bytes()
            return cfg

        def style_files(key):
            examples = Path(__file__).resolve().parents[2] / "examples" / "atelier" / "rei"
            expected = [
                ("saveRecipe", f"Rei-{key}.json", key + ".json"),
                (
                    "saveGuide",
                    f"Rei-{key}-guide.json",
                    "frame.json" if key == "colour" else "look-frame.json",
                ),
            ]
            if key == "look":
                expected.append(("saveShadows", "Rei-shadows.svg", "shadows.svg"))
            else:
                assert page.locator("#saveShadows").count() == 0
            assert page.locator("#kit a").count() == 0
            for ident, output_name, original in expected:
                with page.expect_download() as response:
                    page.locator("#" + ident).click()
                result = response.value
                assert result.suggested_filename == output_name
                assert result.path().read_bytes() == (examples / original).read_bytes()

        def all_angles():
            count = page.locator("#shots button").count()
            for i in range(count):
                page.locator("#shots button").nth(i).click()
                ready(page)

        shot(page, output, "start")
        preference(page, output)
        choose("重ねる")
        page.locator("#swipe input").fill("29.5")
        assert page.locator("#swipe input").input_value() == "29.5"
        shot(page, output, "slider")
        page.keyboard.press("ArrowRight")
        choose("並べる")
        for name in ("Nagi", "Rei", "Yura", "Sora", "Mei"):
            subject(name)
            if name != "Mei":
                choose("新旧比較")
                all_angles()
            choose("仕上がり")
            primary = recipe(name)
            all_angles()
            if name == "Sora":
                choose("修正例")
                assert recipe(name, "revision")["locks"] != primary["locks"]
                shot(page, output, "revision")
                all_angles()
            else:
                assert "修正例" not in page.locator("#sections").inner_text()
            choose("髪の設計")
            thumbnails = set()
            for stage in ("主束", "補助束まで", "毛先まで"):
                choose(stage)
                thumbnails.add(page.locator("#panels img").first.evaluate("el=>el.src.length"))
            assert len(thumbnails) == 3
            if name == "Yura":
                shot(page, output, "hair")
            all_angles()
            choose("肘と膝")
            all_angles()
            if name == "Nagi":
                choose("右肘")
                shot(page, output, "bends")
                choose("重ねる")
                page.locator("#swipe input").fill("30")
                choose("並べる")
            choose("ゲーム表示")
            all_angles()
            if name == "Yura":
                shot(page, output, "game")
            choose("動き")
            all_angles()
            if name == "Yura":
                choose("前髪の別案")
                choices = []
                for kind, selector in (("before", "#savePrior"), ("after", "#saveRecipe")):
                    with page.expect_download() as request:
                        page.locator(selector).click()
                    file = request.value
                    assert file.suggested_filename == f"Yura-fringe-{kind}.json"
                    raw = file.path().read_bytes()
                    if source.name == "index.html":
                        rel = "fringe-before.json" if kind == "before" else "fringe-raised.json"
                        assert raw == (source.parent / name / rel).read_bytes()
                    if study:
                        assert raw == (study / name / ("fringe-" + kind) / "recipe.json").read_bytes()
                    choices.append(json.loads(raw))
                a, b = choices
                assert a["locks"].pop("Center") != b["locks"].pop("Center") and a == b
                assert page.locator("#kit a").count() == 0
                assert page.locator("#shots button").count() == 5
                assert "80 → 4 / 223" in page.locator("#stats").inner_text()
                shot(page, output, "fringe")
                all_angles()
            if name == "Mei":
                assert "輪郭合わせ" not in page.inner_text("#sections")
            else:
                choose("設定画")
                choose("輪郭合わせ")
                stage = page.locator("#phase")
                values = [opt.get_attribute("value") for opt in stage.locator("option").all()]
                assert len(values) == 4
                for phase in values:
                    stage.select_option(phase)
                    all_angles()
                    assert page.locator("#panels img").count() == 3
                if name == "Rei":
                    shot(page, output, "shape")
                choose("顔合わせ")
                assert recipe(name, "portrait")["face"] != primary["face"]
                page.check("#points")
                assert page.locator("#panels svg circle").count() >= 24
                if name == "Nagi":
                    shot(page, output, "marks")
                choose("重ねる")
                page.select_option("#target", "pair")
                page.uncheck("#points")
                choose("並べる")
                if name == "Rei":
                    choose("顔の仕上げ")
                    assert "24点" in page.locator("#stats").inner_text()
                    assert "0画素" in page.locator("#stats").inner_text()
                    style_files("colour")
                    shot(page, output, "colour")
                    all_angles()
                    choose("拡大図")
                    page.select_option("#edition", "eyes")
                    style_files("look")
                    choose("重ねる")
                    page.check("#sourceArt")
                    assert "設定画" in page.locator("#swipe figcaption").inner_text()
                    page.locator("#swipe input").fill("42")
                    page.select_option("#edition", "all")
                    page.uncheck("#sourceArt")
                    ready(page)
                    shot(page, output, "look")
                    all_angles()
                    choose("並べる")
                    choose("新旧比較")
                else:
                    assert "顔の仕上げ" not in page.locator("#sections").inner_text()
            print("GALLERY", name, "all views", flush=True)

        subject("Nagi")
        choose("新旧比較")
        choose("比較方法と数値")
        assert page.locator("dialog[open] tr").count() == 7
        page.keyboard.press("Escape")
        page.set_viewport_size({"width": 390, "height": 844})
        shot(page, output, "mobile")
        choose("大きく表示")
        page.keyboard.press("Escape")
        assert page.locator("#roster").is_visible()
        choose("重ねる")
        shot(page, output, "mobile-slider")
        choose("輪郭合わせ")
        choose("並べる")
        shot(page, output, "mobile-masks")
        choose("顔合わせ")
        page.check("#points")
        shot(page, output, "mobile-face")
        choose("動き")
        shot(page, output, "mobile-motion")
        page.set_viewport_size({"width": 320, "height": 680})
        choose("仕上がり")
        ready(page)
        subject("Rei")
        choose("顔の仕上げ")
        choose("重ねる")
        page.select_option("#edition", "eyes")
        choose("拡大図")
        ready(page)
        style_files("look")
        shot(page, output, "mobile-look")
        page = ctx.new_page()
        page.set_viewport_size({"width": 320, "height": 680})
        page.on("pageerror", lambda e: failures.append(str(e)))
        page.evaluate("()=>{location.hash='preference'}")
        page.set_content(source.read_text(encoding="utf-8"))
        preference(page, output, direct=True)
        assert not failures, failures
        print("ATELIER GALLERY PASS", browser.version)
        browser.close()


if __name__ == "__main__":
    check(*map(Path, sys.argv[1:]))
