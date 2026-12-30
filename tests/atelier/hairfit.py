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


def sectioning():
    from astra_modeler.atelier.coiffure import supported_outline
    from astra_modeler.atelier.face import Face
    from astra_modeler.atelier.sight import rings

    # An isolated pin or a missing patch of ink cannot set the shape
    # of the whole crown. A broad asymmetric silhouette can.
    widths = [[65, 40, 41], [70, 42, 43], [75, 43, 45], [80, 44, 47], [85, 45, 48]]
    narrow = [[65, 40, 41], [70, 42, 43], [75, 121, 11], [80, 44, 47], [85, 45, 48]]
    bounded = supported_outline(narrow)
    assert narrow[2] == [75, 121, 11]
    assert np.allclose(bounded[2], [75, 45.5, 41.5])
    assert np.array_equal(bounded[[0, 1, 3, 4]], np.array(widths)[[0, 1, 3, 4]])
    broad = [[60, 38, 37], [67, 41, 44], [79, 53, 49], [82, 53, 50], [98, 49, 48]]
    assert np.array_equal(supported_outline(broad), broad)
    assert not len(supported_outline([]))

    def fringe(outline=None, **changes):
        cfg = dict(style="bob", fringe="straight", density=0.18, feather=1, tuck="both")
        cfg.update(changes)
        base = {"hair": cfg}
        if outline:
            base["hair_outline"] = outline
        return Layout(resolve(base))

    a, b = fringe(widths), fringe(narrow)
    assert a.outline == widths and b.outline == narrow
    assert any(x["target"] == 121 for x in hairfit.residuals(b)["samples"])
    keys = [f"Veil{i}" for i in range(11)]
    assert all(a.paths[k] == b.paths[k] for k in keys)
    assert len({tuple(a.paths[k][0][:3]) for k in keys}) == 11
    assert np.ptp([a.paths[k][0][2] for k in keys]) > 7
    light = fringe()
    heavy = fringe(density=1)
    assert sum(light.paths[k][4][3] for k in keys) < 0.6 * sum(heavy.paths[k][4][3] for k in keys)
    for density in (0.08, 0.18, 0.44, 0.72, 1):
        for part in (-1, 0, 1):
            layout = fringe(density=density, part=part)
            head = Face(None, layout.face)
            report = hairfit.fringe_taper(layout)
            assert len(report["locks"]) == 11 and not report["review"], (density, part, report)
            for key in keys:
                x, y, t, _, _ = layout.paths[key][0]
                assert abs(x) < head.head(t)[0] and y > head.surface(x, t)
                grid = next(rings(layout, key, layout.records[key]))
                assert np.isfinite(grid).all() and np.ptp(grid[-1], axis=0).max() < 1e-8
    assert fringe(framing=0).paths["RLayer0"][-1][2] < fringe(framing=1).paths["RLayer0"][-1][2]
    assert fringe(tuck="right").paths["LLayer2"] != light.paths["LLayer2"]
    assert fringe(tuck="right").paths["RLayer2"] == light.paths["RLayer2"]
    # A constant spatial diameter must survive a camera-independent twist.
    t = np.linspace(54, 115, 62)
    angle = np.arange(12) * np.pi / 6 + t[:, None] * 0.12
    circle = np.stack((np.cos(angle), np.sin(angle), np.broadcast_to(t[:, None], angle.shape)), axis=2)
    assert hairfit.taper(circle)["drop"] == 0
    assert hairfit.taper(circle[::-1]) is None and hairfit.taper(circle[:23]) is None
    circle[t >= 82, :, :2] *= 0.16
    assert hairfit.taper(circle)["drop"] == 0.84
    print("FRINGE SECTION PASS", flush=True)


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
    sectioning()
    with tempfile.TemporaryDirectory() as root:
        for name in ("Mio", "Cel", "Sora", "Wash", "Jewel", "Ink"):
            exercise(name, Path(root))
    print("HAIR FIT PASS")
