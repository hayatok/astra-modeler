# SPDX-License-Identifier: GPL-3.0-or-later
"""Illustrate specific findings after scoring. All tiles use the source Cycles PNGs."""

import argparse
import base64
import hashlib
import json
import shutil
from pathlib import Path

# Case, camera, top-left corner (same pixel crop for every version), caption.
EXAMPLES = (
    ("eyes03", 1, 181, 251, "目の開きと目尻の向き"),
    ("hair07", 0, 277, 151, "前髪の上で跳ねる束の長さ"),
    ("eyes16", 1, 194, 247, "新版は全案を保留。どちらも見本より大きい目"),
    ("hair11", 1, 197, 218, "まぶたにかかる細い毛先"),
    ("hair16", 0, 198, 221, "星の下にのぞく細い毛先"),
)


def tile(case, label, angle, left, top):
    image = (case / f"{label}-{angle}.png").read_bytes()
    meta = json.loads((case / f"{label}.json").read_text(encoding="utf-8"))
    assert hashlib.sha256(image).hexdigest() == meta["hashes"][angle]
    data = base64.b64encode(image).decode("ascii")
    return f'<div><img src="data:image/png;base64,{data}" style="left:{-left * 1.5}px;top:{-top * 1.5}px"></div>'


def show(pictures, out):
    from playwright.sync_api import sync_playwright

    html = """<!doctype html><html lang=ja><meta charset=utf-8><title>3D 形状の比較</title>
<style>
*{box-sizing:border-box}body{margin:0;padding:14px 20px 22px;background:#f5f6f2;color:#172e39;
font:500 19px/32px system-ui,sans-serif}header,section{display:grid;
grid-template-columns:repeat(3,360px);gap:8px}header{font-weight:700;text-align:center}
header b{display:block;background:#15333b;color:white;border-radius:6px;padding:4px}
header b:last-of-type{background:#00665d}h2{font:inherit;margin:14px 0 6px;display:flex;align-items:center}
strong{font:700 17px monospace;color:#005d53;margin-right:22px}
span{margin-left:auto;color:#445e68;font-size:16px}
div{width:360px;height:198px;overflow:hidden;position:relative;background:white;border-radius:6px}
img{width:960px;position:absolute}
</style><header><b>見本</b><b>v0.7.0</b><b>v0.8.0 の輪郭補正</b></header>"""
    for key, angle, x, y, text in EXAMPLES:
        view = ["−31°", "+34°", "−12°"][angle]
        html += f"<h2><strong>{key.upper()}</strong>{text}<span>水平 {view}</span></h2><section>"
        html += (
            "".join(tile(pictures / key, label, angle, x, y) for label in ("goal", "baseline", "shape"))
            + "</section>"
        )
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=shutil.which("chromium"), headless=True)
        page = b.new_page(viewport={"width": 1136, "height": 340}, offline=True)
        page.set_content(html, timeout=150000)
        page.evaluate("Promise.all([...document.images].map(i=>i.decode()))")
        assert page.evaluate("[...document.images].every(i=>i.naturalWidth===640)")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.screenshot(full_page=True, path=out, timeout=120000)
        b.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("pictures", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    show(a.pictures, a.out)
