# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the shipped silhouette fit, independent overrides and editable guide round trips."""

import json
import sys
import tempfile
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from astra_modeler.atelier import groom, guides, hairfit, measure
from astra_modeler.atelier.hair import Layout
from astra_modeler.atelier.settings import resolve
from astra_modeler.spec import read


def rejects(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError(str(fn))


def synthetic():
    # A deliberately asymmetric subject. Unknown rows at the bottom
    # cannot acquire observations by extrapolating the edge of the crop.
    image = np.full((420, 430, 3), 251, dtype=np.uint8)
    image[18:, 52:355] = [71, 46, 68]
    image[144:, 171:245] = [239, 174, 146]
    cell = {"camera": {"yaw": 0, "roll": 0, "pitch": 0, "scale": 3, "offset": [210, 250]}}
    r = hairfit.profile(image, cell, "split")
    assert 11 <= r["suggested"]["opening"] <= 13
    assert 81 <= r["suggested"]["hairline"] <= 84
    assert r["hair_outline"][0][1] > r["hair_outline"][0][2] + 3
    assert hairfit.profile(image, cell, "straight")["suggested"] == {"construction": "contour"}
    rejects(hairfit.profile, image, {"camera": {**cell["camera"], "yaw": 9}}, "split")
    rejects(hairfit.profile, np.zeros_like(image), cell, "split")
    rejects(hairfit.profile, image[:22], cell, "split")
    rejects(hairfit.profile, image, {}, "straight")
    rejects(resolve, {"hair_outline": [[55, 40, 45], [66, 57, 51], [66, 53, 52]]})
    rejects(resolve, {"hair_outline": [[55, -2, 45], [66, 57, 51], [78, 53, 52]]})
    rejects(resolve, {"hair_outline": [[55, 40, 45], [66, 57, 51], [78, float("nan"), 52]]})
    assert Layout(resolve({})).cut
    assert not Layout(resolve({"hair": {"style": "braids"}})).cut


def exercise(name, root):
    art = ROOT / "examples/styles"
    seed = resolve(read(ROOT / "examples/cuts" / (name + ".json")))
    layout = measure.guide(read(art / (name + "-guide.json")))
    _, report = measure.solve(seed, layout, apply=False)
    guide = measure.registered(layout, report)
    draft, fit = hairfit.fit(seed, guide, art / (name + ".png"))
    assert not seed.get("hair_outline") and draft["face"] == seed["face"]
    assert draft["hair_outline"] == fit["hair_outline"]
    design = Layout(draft)
    assert design.cut and resolve(draft) == draft
    assert len(design.outline) >= 12 and len(design.records) > 40
    assert design.description() == Layout(json.loads(json.dumps(draft))).description()
    path = root / (name + ".svg")
    path.write_text(groom.sheet(design, name), encoding="utf-8")
    restored, _ = groom.apply(draft, path)
    assert restored == draft
    scene = guides.make(bpy.context, draft)
    assert guides.read(scene) == draft
    assert len([o for o in scene.objects if o.name.startswith("Reference •")]) == 2
    if name == "Mio":
        # Edit the parent tip while keeping the child's local displacement.
        k = "Veil5"
        child = next(c for c, r in design.records.items() if r["parent"] == k)
        o = next(o for o in scene.objects if o.get(guides.KEY) == k)
        o.data.splines[0].bezier_points[-1].co.x += 2.0 * float(guides.SCALE[0])
        bpy.context.view_layer.update()
        edited = guides.read(scene)
        changed = Layout(edited)
        assert list(edited["locks"]) == [k] and changed.paths[k] != design.paths[k]
        assert changed.paths[child] != design.paths[child]
        assert changed.paths["Veil4"] == design.paths["Veil4"]
        edited["locks"][child] = design.paths[child]
        assert Layout(resolve(edited)).paths[child] == design.paths[child]
        distance = hairfit.residuals(design)
        assert distance["largest"] and len(distance["samples"]) == 2 * len(design.outline)
        assert all(m["lock"] in design.paths for m in distance["largest"])
        rejects(hairfit.fit, resolve({"hair": {"style": "braids"}}), guide, art / (name + ".png"))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    print("CUT", name, len(design.outline), len(design.records), flush=True)


if __name__ == "__main__":
    assert __debug__
    synthetic()
    with tempfile.TemporaryDirectory() as root:
        for name in ("Mio", "Cel", "Sora", "Wash", "Jewel", "Ink"):
            exercise(name, Path(root))
    print("HAIR FIT PASS")
