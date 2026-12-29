# SPDX-License-Identifier: GPL-3.0-or-later
"""Check all twelve registered cutouts on the supplied example sheets before a study."""

import sys
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from astra_modeler.atelier import measure, sheets
from astra_modeler.registration import crop_slice, image_data
from astra_modeler.spec import read


def check(name):
    source = ROOT / "examples/atelier"
    plan = measure.guide(read(source / (name.lower() + "-guide.json")))
    rgb, alpha = image_data(source / (name + ".png"))
    height, width = alpha.shape
    assert set(plan["views"]) == {"front", "side", "back"}
    for view, cell in plan["views"].items():
        y, x = crop_slice(cell, (width, height))
        mask = sheets.mask(rgb[y, x], alpha[y, x], plan["threshold"])
        assert not sheets.touches_border(mask), (name, view, "tight crop")
        # Adjacent poses can be closer than the extent of the character in X.
        # A second crop grows the available background on all four sides.
        # Verify that no extra rows of fingers or tips of hair were missed.
        r = slice(max(y.start - 8, 0), min(y.stop + 8, height))
        c = slice(max(x.start - 8, 0), min(x.stop + 8, width))
        larger = sheets.mask(rgb[r, c], alpha[r, c], plan["threshold"])
        expanded = np.pad(
            mask, ((y.start - r.start, r.stop - y.stop), (x.start - c.start, c.stop - x.stop))
        )
        difference = int(np.count_nonzero(larger != expanded))
        print(name, view, "pixels", mask.sum(), "change", difference, flush=True)
        assert not difference, (name, view, difference)


if __name__ == "__main__":
    for case in ("Nagi", "Rei", "Sora", "Yura"):
        check(case)
    print("ATELIER DRAWINGS PASS", bpy.app.version_string)
