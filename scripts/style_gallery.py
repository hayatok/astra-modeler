# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline Japanese comparison. Requires ImageMagick and optionally Playwright."""

import argparse
import json
import os
import shutil
from pathlib import Path

from portrait_gallery import display_copy
from style_kit import REVIEW, VIEWER
from style_report import ART, DOC, EVIDENCE, LABELS, SUBJECTS, digest, read

TEMPLATE = Path(__file__).with_suffix(".html")
NOTES = {
    "Cel": "瞳の色面を二段に絞り、鼻筋と輪郭を強めました。髪が横に張り、原画より耳が隠れています。",
    "Wash": "頬からあごの輪郭線を細くし、瞳に淡い色を散らしました。斜めからは輪郭が背景に溶けやすく、髪の軽さにも差があります。",
    "Jewel": "瞳の星形の光と赤い唇、頬の縁に回る光が自信のある笑顔を支えます。額の開きと髪の流れは原画と異なります。",
    "Ink": "鼻筋と下唇に斜線を入れ、髪の白い筋の本数を増やしました。あごと首は原画より整った線で、こめかみの後れ毛も少なめです。",
    "Sora": "初回の評価を受けて、セル画の歯と舌の間を暗くしました。目頭側の白目と鼻の影にはまだ差があります。",
    "Mio": "目の周りの陰影と薄い輪郭が繊細な表情に合います。眉の内側が直線的で、前髪にも原画のような透け感が足りません。",
}
PRESETS = {"cel": "セル画", "jewel": "ゲーム調", "wash": "水彩", "ink": "白黒漫画"}


def scores(row):
    features = row["features"]
    return [
        features["front"]["head"],
        features.get("turn", {}).get("head"),
        row["diagnostics"]["thumbnail_error"]["12"]["face"],
        row["error_px"]["pupils"],
    ]


def build(source):
    study = read(EVIDENCE / "study.json")
    follow = read(EVIDENCE / "followup.json")
    people = {}
    for name, entry in study["subjects"].items():
        reference = ART / (name + ".png")
        assert entry["inputs"][reference.name] == digest(reference)
        images = {"art.front": display_copy(reference, 0), "art.turn": display_copy(reference, 887)}
        rating = {}
        for phase, row in entry["variants"].items():
            for key, frame in row["capture"]["frames"].items():
                path = source / phase / name / (key + ".png")
                assert digest(path) == frame["sha256"]
                images[phase + "." + key] = display_copy(path)
            rating[phase] = scores(row)
        result = entry["variants"]["v12"]
        state = "画風の調整に使った設定画"
        if entry["new_character"]:
            state = "画風の調整後に追加した顔"
        people[name] = dict(
            title=LABELS[name],
            status=state,
            roles=entry["roles"],
            scores=rating,
            images=images,
            preset=PRESETS[result["style"]["preset"]],
            note=NOTES[name],
            cues=[row["label"] for row in result["diagnostics"]["cues"][:3]],
        )
    looks = {}
    for k in ("cel", "wash", "jewel", "ink"):
        path = source / "looks" / k / "Cel/front.png"
        assert digest(path) == follow["fixed_looks"][k]["front"]
        looks[k] = display_copy(path)
    previous = source / "round6/v12/Sora/front.png"
    mio = source / "refine/Mio/front.png"
    before = follow["observed"]["Sora"]
    code = next(k for k, v in before["roles"].items() if v == "v12")
    assert digest(previous) == before["images"][code + "-front.png"]
    assert digest(mio) == follow["manual"]["frames"]["manual/Mio/front.png"]
    extra = {"Mio": display_copy(mio), "Sora": display_copy(previous)}
    payload = dict(people=people, looks=looks, extra=extra)
    content = json.dumps(payload, ensure_ascii=True, separators=(",", ":"), allow_nan=False).replace(
        "<", r"\u003c"
    )
    REVIEW.write_text(
        TEMPLATE.read_text(encoding="utf-8").replace("__PORTRAITS__", content), encoding="utf-8"
    )
    print(REVIEW.name, REVIEW.stat().st_size, "bytes", flush=True)


def inspect():
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    from playwright.sync_api import sync_playwright

    class Local(BaseHTTPRequestHandler):
        def do_GET(self):
            path = {"/review": REVIEW, "/jewel": VIEWER}.get(self.path.partition("?")[0])
            if path is None:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(path.stat().st_size))
            self.end_headers()
            with path.open("rb") as f:
                shutil.copyfileobj(f, self.wfile)

    with sync_playwright() as pw, ThreadingHTTPServer(("127.0.0.1", 0), Local) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}"
        browser = pw.chromium.launch(
            args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
            executable_path=os.getenv("CHROMIUM") or shutil.which("chromium"),
        )
        errors = []
        page = browser.new_page(viewport=dict(width=1360, height=900))
        page.set_default_timeout(25000)
        page.on("pageerror", lambda e: errors.append(str(e)))

        page.goto(base + "/review")
        for w in (375, 1360):
            page.set_viewport_size(dict(width=w, height=955))
            for key in SUBJECTS:
                page.click(f'[data-name="{key}"]')
                for view in ("turn", "side", "blink", "joy", "front"):
                    page.click(f'[data-view="{view}"]')
                    assert page.locator("#panels .base").count() == 3
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), (key, view, w)
                    assert page.is_disabled("#variant") == (view != "front")
                    assert page.is_disabled("#blend") == (view != "front")
            page.select_option("#variant", "style-only")
            assert page.locator("#panels figcaption").last.inner_text().startswith("画風のみ")
            for zoom in ("thumb", "eyes", "mouth", "face", "all"):
                page.select_option("#scale", zoom)
            page.fill("#blend", "47")
            assert page.locator(".veil").last.evaluate("i=>i.style.opacity") == "0.47"
            page.click("#hide")
            assert page.locator("#panels figcaption").last.inner_text() == "B"
            assert page.is_hidden("#report") and page.is_hidden("#variant")
            page.click('[aria-label="画風 A"]')
            if page.is_disabled("#save"):
                page.click('[aria-label="画風 B"]')
            with page.expect_download() as download:
                page.click("#save")
            response = json.loads(download.value.path().read_text(encoding="utf-8"))
            assert response["rows"]["Mio"]["versions"]["style"] in ("v11", "v12")
            page.click("#reveal")
            assert page.is_visible("#report")
            assert page.locator("#metrics tr").count() == 3
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            page.click("#show")
            page.click("#more summary")
            assert page.locator("#looks img").count() == 4
            page.click("#more summary")
            assert not errors, errors
            print("GALLERY PASS", w, flush=True)
        page.set_viewport_size(dict(width=1480, height=1000))
        for plate, count in (("front", 18), ("turn", 18), ("looks", 4), ("expressions", 18), ("finish", 6)):
            page.goto(base + "/review?plate=" + plate)
            page.wait_for_selector("#print:visible")
            page.evaluate("Promise.all([...document.images].map(i=>i.decode()))")
            assert page.locator("#print img").count() == count
            assert page.evaluate(
                "[...document.images].every(i=>i.naturalWidth==887 && i.naturalHeight==887)"
            )
            page.locator("#print").screenshot(path=DOC / (plate + ".jpg"), type="jpeg", quality=96)
        assert not errors, errors
        page.goto(base + "/jewel")
        page.wait_for_selector('[data-frame="face"]:enabled')
        page.click('[data-frame="face"]')
        page.click('[data-view="35,0"]')
        page.wait_for_function('document.querySelector("#angle").textContent.includes("35°")')
        page.click("#play")
        page.wait_for_function('Number(document.querySelector("#time").value)>0')
        page.click("#play")
        assert not errors, errors
        print("JEWEL WEBGL PASS", flush=True)
        browser.close()
        server.shutdown()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument(
        "--verify", action="store_true", help="Run gallery tests and create the contact sheets"
    )
    parser.add_argument(
        "--check-only", action="store_true", help="Use the existing HTML instead of rebuilding"
    )
    args = parser.parse_args()
    if not args.check_only:
        build(args.source)
    if args.verify:
        inspect()
