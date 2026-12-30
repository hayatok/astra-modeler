# SPDX-License-Identifier: GPL-3.0-or-later
"""Fast visual diagnostics on the six real sheets. Python with NumPy and Pillow."""

import copy
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from astra_modeler.atelier import impression, style, trace


def rejects(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError(f"Invalid input accepted by {fn.__name__}")


def test_guides():
    expected = {"Cel": "cel", "Jewel": "jewel", "Ink": "ink", "Wash": "wash", "Sora": "cel", "Mio": "wash"}
    for key, want in expected.items():
        root = ROOT / "examples/styles"
        cell = json.loads((root / (key + "-guide.json")).read_text(encoding="utf-8"))["portrait"]
        with Image.open(root / (key + ".png")) as im:
            front = np.asarray(im.convert("RGB"))[:, :887]
        info = style.recommend(front, cell)
        assert info["suggested"]["preset"] == want, (key, info)
        new = copy.deepcopy(cell)
        for mark in new["check"]:
            new["marks"][mark] = [1, 1]
        assert style.recommend(front, new) == info
        identity = impression.assess(front, front, new)
        assert all(v == 0 for row in identity["thumbnail_error"].values() for v in row.values())
        assert all(item["delta"] == 0 for item in identity["cues"])
        shifted = impression.assess(front, np.roll(front, 32, axis=0), cell)
        assert shifted["thumbnail_error"]["12"]["face"] > 0.1
        rejects(style.recommend, np.zeros_like(front), cell)
        rejects(style.recommend, front, dict(cell, yaw=40))
        assert "skip" in impression.assess(front, front, dict(cell, yaw=40))
        assert "skip" in impression.assess(front, front[::2], cell)
        print(key, want, info["suggested"])


def test_boundary():
    line = np.full((9, 150), 238.0)
    line[:2, 17:21] = 10
    assert trace.iris_boundary(line, 119) is None
    line[:, 17:21] = 10
    assert trace.iris_boundary(line, 119) is None
    line[:, 35:110] = 44
    assert abs(trace.iris_boundary(line, 119) - 35) <= 2
    assert trace.iris_boundary(line[:2], 119) is None


def test_limits():
    palette = {}
    c = np.array([0.2, 0.1, 0.46])
    for name in style.PRESETS:
        a = style.Look(dict(preset=name, strength=0, outline_weight=0.4))
        assert a.amount == 0 and a.blend(wash=0, cel=0, ink=0, jewel=0) == 1
        assert np.array_equal(a.mono(c), c)
        assert a.line("8844FF", 3, "skin", palette) == ("8844FF", 3)
    assert np.ptp(style.Look(dict(preset="ink")).mono(c)) < 1e-7


if __name__ == "__main__":
    test_limits()
    test_boundary()
    test_guides()
    print("STYLE PASS")
