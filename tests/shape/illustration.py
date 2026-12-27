# SPDX-License-Identifier: GPL-3.0-or-later
"""Show a real drawing next to matched Cycles renders, with optional aligned contour overlays."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from reference import load, matched  # noqa: E402

VIEWS = [(0, 0, 0), (-29, 0, 0), (30, 10, 0)]


def render(old, new, out):
    import bpy
    from render import KEY, draw

    bpy.ops.wm.read_factory_settings(use_empty=True)
    comparison = matched(old, new)
    choices = {}
    for v, path in zip(["base", "prior", "new"], [new, old, new]):
        row = load(path / comparison[v]["selection"] / "recipe.json")["character"][0]
        choices[v] = (row, KEY)
    draw(out, choices, angles=VIEWS, center=(0, -0.225, 8.98), span=1.45, size=1024, samples=12)


def loops(path, valid_path, offset, focus):
    import cv2 as cv
    import numpy as np

    data = cv.imdecode(np.frombuffer(path.read_bytes(), np.uint8), cv.IMREAD_GRAYSCALE)
    valid = cv.imdecode(np.frombuffer(valid_path.read_bytes(), np.uint8), cv.IMREAD_GRAYSCALE)
    assert valid.shape == data.shape
    # Omit boundaries created by the crop or an ignored region (for example, a hair clip).
    support = cv.erode(valid, np.ones((3, 3), np.uint8), borderType=cv.BORDER_CONSTANT, borderValue=0)
    paths, _ = cv.findContours(data, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_NONE)
    left, top = offset
    cx, cy, side = focus
    result = []
    for curve in paths:
        if len(curve) < 3:
            continue
        broken = True
        for px, py in curve[:, 0].tolist() + curve[:1, 0].tolist():
            if not support[py, px]:
                broken = True
                continue
            x = 0.5 + (px + left + 0.5 - cx) / side
            y = 0.5 + (py + top + 0.5 - cy) / side
            result.append(("M" if broken else "L") + f"{1024 * x:.2f} {1024 * y:.2f}")
            broken = False
    return "".join(result)


def panel(name, old, new, folder, pixels, *, focus=None, ref="face"):
    import cv2 as cv
    import numpy as np

    a, b = load(old / "fit.json"), load(new / "fit.json")
    comparison = matched(old, new)
    target = new / "base" / (ref + ".crop.png")
    image = cv.imdecode(np.frombuffer(target.read_bytes(), np.uint8), cv.IMREAD_COLOR)
    h, w = image.shape[:2]
    if focus is None:
        focus = [396, 512 - (8.98 - 8.63) * 380, 1.45 * 380]
    cx, cy, side = focus
    crop = [w / side, 0.5 - cx / side, 0.5 - cy / side]
    traces, images = {}, {"art": pixels.image(target, b["candidates"][0]["files"][target.name])}
    for key, path, report in [("art", new, b), ("base", new, b), ("prior", old, a), ("new", new, b)]:
        selection = "base" if key == "art" else comparison[key]["selection"]
        chosen = next(c for c in report["candidates"] if c["id"] == selection)
        traces[key] = {}
        for t in report["targets"]:
            if t["ref"] != ref:
                continue
            filename = t["id"] + (".mask.png" if key == "art" else ".model.png")
            source = path / selection / filename
            assert hashlib.sha256(source.read_bytes()).hexdigest() == chosen["files"][filename]
            valid = path / "base" / (t["id"] + ".valid.png")
            traces[key][t["id"]] = loops(source, valid, t["roi"][:2], focus)
        if key != "art":
            images[key] = pixels.views(folder, key)
    assert all(traces["art"].values())
    return dict(name=name, part=b["part"], images=images, traces=traces, scores=comparison, crop=crop)


def write(panels, pixels, out):
    template = (HERE.parents[1] / "docs/v8/illustration.html").read_text(encoding="utf-8")
    assert template.count("@@DATA@@") == 1
    payload = json.dumps(
        dict(views=VIEWS, images=pixels.urls, panels=panels),
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )
    with out.open("x", encoding="utf-8", newline="\n") as f:
        f.write(template.replace("@@DATA@@", payload.replace("<", "\\u003c")))
    print(out, len(panels), len(pixels.urls), out.stat().st_size)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    cmd = p.add_subparsers(dest="action", required=True)
    draw_parser = cmd.add_parser("render")
    for key in ("old", "new", "folder"):
        draw_parser.add_argument(key, type=Path)
    review = cmd.add_parser("review")
    review.add_argument(
        "--case", nargs=4, action="append", required=True, metavar=("NAME", "OLD", "NEW", "SHOTS")
    )
    review.add_argument("out", type=Path)
    args = p.parse_args(sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else None)
    if args.action == "render":
        render(args.old, args.new, args.folder)
    else:
        from gallery import Images

        pixels = Images()
        rows = [
            panel(name, Path(old), Path(new), Path(folder), pixels) for name, old, new, folder in args.case
        ]
        write(rows, pixels, args.out)
