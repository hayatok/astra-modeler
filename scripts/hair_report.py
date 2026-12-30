# SPDX-License-Identifier: GPL-3.0-or-later
"""Measure the visible outline at a fixed camera. Run outside Blender with numpy/Pillow."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "examples/styles"
SUBJECTS = ("Cel", "Wash", "Jewel", "Ink", "Sora", "Mio")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def rgb(path):
    with Image.open(path) as source:
        img = source.convert("RGB")
        w, h = img.size
        if w not in (h, 2 * h):
            raise ValueError("Expected a square portrait or a two-panel reference")
        return np.asarray(img.crop((0, 0, h, h)), dtype=np.int16)


def outline(a):
    n = len(a)
    p = n // 20
    edges = np.concatenate((a[:p, :p], a[:p, -p:]), axis=1)
    paper = np.median(edges, axis=(0, 1))
    fg = abs(a - paper).max(axis=-1) > 24
    # Reject isolated pixels. Never translate, rescale or re-align the subject.
    support = np.lib.stride_tricks.sliding_window_view(np.pad(fg, ((0, 0), (2, 2))), 5, axis=1)
    solid = (support.sum(axis=-1) >= 3) & fg
    left = solid.argmax(axis=1)
    right = n - 1 - solid[:, ::-1].argmax(axis=1)
    return np.stack([left, right], axis=1)


def measure(a, ref):
    n = len(ref)
    if a.shape != ref.shape:
        raise ValueError("Different frame sizes")
    band = slice(round(0.08 * n), round(0.67 * n))
    orig = outline(ref)
    render = outline(a)
    base = orig[band]
    test = render[band]
    if not np.all((test[:, 1] > test[:, 0]) & (base[:, 1] > base[:, 0])):
        raise ValueError("No visible subject in sampled area")
    error = abs(test - base)

    def val(x):
        return round(float(x), 3)

    def width(row):
        return val((row[:, 1] - row[:, 0] + 1).mean())

    start, stop = round(0.10 * n), round(0.20 * n)
    return dict(
        mean_px=val(error.mean()),
        left_px=val(error[:, 0].mean()),
        right_px=val(error[:, 1].mean()),
        p90_px=val(np.percentile(error, 90)),
        clipped=int(np.count_nonzero((test[:, 0] == 0) | (test[:, 1] == n - 1))),
        upper_width=width(render[start:stop]),
        target_width=width(orig[start:stop]),
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folders", type=Path, nargs="+")
    p.add_argument("--names", nargs="+", default=SUBJECTS)
    args = p.parse_args()
    results = {}
    for name in args.names:
        source = ART / (name + ".png")
        ref = rgb(source)
        sample = {}
        for folder in args.folders:
            path = folder / name / "front.png"
            sample[folder.name] = dict(**measure(rgb(path), ref), sha256=digest(path))
        results[name] = dict(source=digest(source), frame=len(ref), runs=sample)
    print(
        json.dumps(
            dict(
                subjects=results,
                unit="px",
                region=[0.08, 0.67],
                upper=[0.1, 0.2],
                note="Mean absolute error across the outer left and right boundaries at fixed rows in the front portrait. Includes visible ears, accents, and any occluders. Not a score of beauty, full shape or fit to unseen subjects.",
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
