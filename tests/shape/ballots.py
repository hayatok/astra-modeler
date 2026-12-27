# SPDX-License-Identifier: GPL-3.0-or-later
"""Separate a randomized side key from the observation sheets. Keep all odd-numbered cases."""

import argparse
import base64
import json
import random
from pathlib import Path


def allocate():
    rng = random.SystemRandom()
    jobs = []
    for part in ("eyes", "hair"):
        indices = list(range(1, 25, 2))
        rng.shuffle(indices)
        for i, index in enumerate(indices):
            sides = ["baseline", "shape"]
            if i % 2:
                sides.reverse()
            jobs.append(dict(case=f"{part}{index:02d}", sides=sides))
    rng.shuffle(jobs)
    return jobs


def board(part, images):
    # The crops depend only on the part and the fixed camera angles.
    wide = 448
    height = 224 if part == "eyes" else 341
    offsets = (
        [(-177, -235), (-13, -240), (-129, -337)]
        if part == "eyes"
        else [(-171, -34), (-24, -32), (-124, -79)]
    )

    def tile(path, x, y):
        data = base64.b64encode(path.read_bytes()).decode("ascii")
        return f'<div><img style="left:{x}px;top:{y}px" src="data:image/png;base64,{data}" alt=""></div>'

    content = "".join(tile(images[label][i], *offsets[i]) for i in range(3) for label in range(3))
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>Blind comparison</title>
    <style>
    *{{box-sizing:border-box}}
    body{{margin:0;padding:4px;display:grid;gap:4px;grid-template-columns:repeat(3,{wide}px);
      background:#11212c;color:white;font:600 20px/38px system-ui;text-align:center}}
    div{{width:{wide}px;height:{height}px;overflow:hidden;position:relative}}
    img{{position:absolute}}
    </style><header>Reference / {part}</header><header>A</header><header>B</header>{content}</html>"""


def sheets(choices, root, out):
    import shutil

    from playwright.sync_api import sync_playwright

    out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, executable_path=shutil.which("chromium"))
        page = browser.new_page(viewport={"width": 1360, "height": 128})
        for i, row in enumerate(choices, 1):
            case = root / row["case"]
            images = [[case / f"{label}-{j}.png" for j in range(3)] for label in ["goal", *row["sides"]]]
            page.set_content(board(row["case"][:4], images))
            page.evaluate("Promise.all(Array.from(document.images,im=>im.decode()))")
            page.screenshot(path=out / f"{i:02}.png", full_page=True)
        browser.close()


def tally(choices, answers):
    assert len(choices) == len(answers) == 24
    values = []
    for i, (entry, choice) in enumerate(zip(choices, answers), 1):
        assert choice["pick"] in ("A", "B", "=") and choice["note"]
        pick = choice["pick"]
        winner = "tie" if pick == "=" else entry["sides"][0 if pick == "A" else 1]
        values.append(dict(number=i, **entry, **choice, winner=winner))
    for part in ("eyes", "hair"):
        data = [d for d in values if d["case"].startswith(part)]
        assert len(data) == 12 and sum(k["sides"][0] == "shape" for k in data) == 6
        print(part, {k: sum(d["winner"] == k for d in data) for k in ("shape", "tie", "baseline")})
    return values


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("key", type=Path)
    p.add_argument("--prepare", action="store_true")
    p.add_argument("--root", type=Path)
    p.add_argument("--votes", type=Path)
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    if a.prepare:
        with a.key.open("x", encoding="utf-8") as f:
            json.dump(allocate(), f)
    elif a.root:
        sheets(json.loads(a.key.read_text(encoding="utf-8")), a.root, a.out)
    else:
        rows = tally(
            json.loads(a.key.read_text(encoding="utf-8")), json.loads(a.votes.read_text(encoding="utf-8"))
        )
        with a.out.open("x", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=2)
            f.write("\n")
