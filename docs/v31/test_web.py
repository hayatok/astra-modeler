# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline test for the generated HTML. No access to outside sites."""

import argparse
import json
import os
import shutil
from pathlib import Path

from playwright.sync_api import sync_playwright


def test(file, folder, film):
    folder.mkdir(exist_ok=True, parents=True)
    events = []
    report = {"tested": file.name, "viewports": []}
    with sync_playwright() as api:
        browser = api.chromium.launch(
            executable_path=os.getenv("CHROMIUM", shutil.which("chromium")),
            args=["--disable-dev-shm-usage"],
        )
        report["chromium"] = browser.version
        ctx = browser.new_context(viewport={"width": 1280, "height": 900}, device_scale_factor=1)
        ctx.set_offline(True)
        page = ctx.new_page()
        page.set_default_timeout(120000)
        page.on("pageerror", lambda err: events.append(str(err)[:230]))
        page.on(
            "request",
            lambda req: (
                events.append(req.url[:100]) if req.url.startswith(("http://", "https://")) else None
            ),
        )
        page.on("console", lambda msg: events.append(msg.text[:150]) if msg.type == "error" else None)
        page.set_content(file.read_text(encoding="utf8"), wait_until="load")

        def ready():
            page.evaluate(
                "async()=>{await Promise.all(Array.from(document.images,i=>i.decode())); await document.fonts.ready; await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))}"
            )
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
            assert not events, events

        def shot(name, t=None):
            ready()
            target = page.locator(t) if t else page
            target.screenshot(path=folder / (name + ".png"), animations="disabled")

        def click(sel):
            page.locator(sel).click()

        def active(sel):
            return page.locator(sel).get_attribute("aria-pressed") == "true"

        ready()
        if film:
            assert page.locator("video").count() == 1
            v = page.evaluate("""async()=>{const v=document.querySelector('video');
                if(v.readyState<1)await new Promise((r,e)=>{v.onloadedmetadata=r;v.onerror=e});
                await v.play(); await new Promise((r,e)=>{v.ontimeupdate=()=>{if(v.currentTime>0.1)r()};v.onerror=e});
                v.pause();v.currentTime=1.75;await new Promise(r=>{v.onseeked=r});
                return {duration:v.duration,width:v.videoWidth,height:v.videoHeight,seek:v.currentTime,play:v.played.length}
            }""")
            assert (
                v["duration"] == 4
                and v["width"] == 720
                and v["height"] == 1080
                and v["play"] > 0
                and abs(v["seek"] - 1.75) < 0.001
            ), v
            report["movie"] = v
        shot("hero")
        assert "81.75" in page.locator("#delta").inner_text()
        shot("compare", ".viewer")
        click('[data-preset="edges,both,side"]')
        assert active('[data-shot="side"]')
        assert "83.32%" in page.inner_text("#delta")
        click("#swap")
        assert page.locator("#left").input_value() == "both"
        cut = page.locator("#cut")
        cut.focus()
        cut.press("Home")
        assert cut.input_value() == "0"
        cut.press("End")
        assert cut.input_value() == "100"
        cut.press("ArrowLeft")
        assert cut.input_value() == "99"
        for kind in ["front", "side", "portrait", "hem"]:
            click('[data-shot="' + kind + '"]')
            assert active('[data-shot="' + kind + '"]')
            for val in ["maps", "tailored", "final", "drawing"]:
                page.locator("#left").select_option(val)
                ready()
                assert page.evaluate("document.querySelector('#imgLeft>img').naturalWidth>0")
        click('[data-preset="drawing,final,front"]')
        shot("reference", ".viewer")
        click('[data-preset="tailored,final,portrait"]')
        shot("portrait", ".viewer")
        for plane in ("head", "skirt"):
            click('[data-part="' + plane + '"]')
            ready()
            assert page.locator("#chart path").count() == 4
            shot(plane, ".plotbox")
        for panel in ["face", "skirt", "normal_sheet", "turnaround", "drawing"]:
            click('[data-sheet="' + panel + '"]')
            ready()
            assert active('[data-sheet="' + panel + '"]')
        click('[data-preset="start,both,hem"]')
        assert page.locator("#video li").count() == 6
        for width in (1280, 970, 755, 690, 390, 330):
            page.set_viewport_size(dict(width=width, height=824))
            ready()
            report["viewports"].append(width)
            assert page.evaluate("document.querySelector('#imgRight').clientHeight>240")
            if width == 390:
                page.evaluate("scrollTo(0,0)")
                shot("mobile")
                shot("mobile-comparison", ".viewer")
                shot("mobile-skirt", ".plotbox")
                shot("mobile-stage", "#motion")
        browser.close()
    assert not events, events
    report["errors"] = events
    (folder / "checked.json").write_text(json.dumps(report, indent=2) + "\n")
    print("WEB PASS", report, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("source", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--film", action="store_true")
    a = p.parse_args()
    test(a.source, a.out, a.film)
