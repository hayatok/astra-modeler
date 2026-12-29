# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent coverage and provenance checks on the outline pass."""

import sys
import tempfile
from copy import deepcopy
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from astra_modeler.atelier import measure, outline, sheets
from astra_modeler.atelier.settings import resolve
from astra_modeler.images import png
from astra_modeler.spec import digest, read


def intervals():
    xy = np.array([[2, 0], [12, 0], [12, 11], [2, 11], [7, 6], [22, 6], [22, 13], [7, 13]], float)
    f = np.array([[0, 1, 2], [0, 2, 3], [4, 5, 6], [6, 7, 4]])
    expected = np.zeros((15, 20), bool)
    expected[:11, 2:12] = True
    expected[6:13, 7:] = True
    for stride in (1, 2, 4):
        pixels, e, t, xy_out, normal, sign = outline.scan(xy, f, expected.shape, stride)
        assert np.array_equal(pixels, expected[::stride])
        np.testing.assert_allclose((xy[e[:, 0]] * (1 - t[:, None]) + xy[e[:, 1]] * t[:, None]), xy_out)
        np.testing.assert_allclose(-normal[:, 0], sign)
        assert not any((xy_out[:, 1] >= 6) & (xy_out[:, 1] < 11) & (xy_out[:, 0] > 2))
        assert ((0 <= t) & (t <= 1)).all()
    assert not outline.scan(xy + 23, f, expected.shape, 1)[0].any()


def overshoot():
    """The slab is twelve pixels wider on the left than the source cell."""
    ctx = bpy.context
    scene = ctx.scene
    old = scene.camera
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 1
    scene.cycles.use_denoising = False
    bpy.ops.mesh.primitive_cube_add(size=2, location=(-0.125, 0, 1.0))
    block = ctx.object
    block.scale = (0.425, 0.055, 1.0)
    for ob in scene.objects:
        if ob != block and ob.type == "MESH":
            ob.hide_render = True
    cell = dict(crop=[6, 0, 64, 192], origin=[32, 16, 176])
    plan = measure.guide(dict(format="astra-measure-1", views=dict(front=cell)))
    untouched = deepcopy(plan)
    drawing = np.full((192, 82, 3), 255, dtype=np.uint8)
    drawing[16:176, 7:62] = 20
    # Neighbouring figures must not become part of this mask.
    drawing[8:185, :5] = 97
    drawing[8:185, -10:] = 70
    with tempfile.TemporaryDirectory() as tmp:
        parent = Path(tmp)
        png(parent / "art.png", drawing)
        result = sheets.compare(scene, parent / "art.png", plan, parent, 2.0)["views"]["front"]
        assert result["reference_pixels"] == 55 * 160
        assert result["model_outside_crop_px"] == 12 * 160
        assert result["model_pixels"] == 68 * 160
        assert abs(result["iou"] - 55 / 68) < 1e-9
        assert not result["cropped"] and not result["reference_at_edge"]
        pad = result["padding_px"]
        assert result["origin"] == cell["origin"]
        assert result["canvas_origin"] == [v + pad for v in cell["origin"]]
        assert scene.camera == old and plan == untouched
        plate = outline.plates(plan, parent / "art.png", 2.0)[0]
        assert plate.pixels.shape == (192 + 2 * pad, 64 + 2 * pad)
        assert plate.pixels.sum() == 55 * 160
        assert not plate.pixels[:, :pad].any()
        np.testing.assert_allclose(plate.project(np.array([[-0.55, 0.0, 2.0]])), [[-12 + pad, 16 + pad]])
    print("ATELIER MARGIN PASS")


def study():
    sheets = ROOT / "examples/atelier"
    cfg = resolve(read(sheets / "nagi.json"))
    layout = measure.guide(read(sheets / "nagi-guide.json"))
    src = sheets / "Nagi.png"
    seed, marks = measure.solve(cfg, layout, apply=True)
    before = deepcopy(seed)
    result, record = outline.refine(seed, layout, src)
    assert before == seed and marks["applied"]
    assert record["applied"] and record["drawing_sha256"] == digest(src)
    assert record["after"]["mean"] > record["before"]["mean"] + 0.01
    assert record["after"]["marks_rms"] <= max(3.4, record["before"]["marks_rms"] + 1.7)
    assert list(record["after"]["outline"]) == ["front", "side"]
    assert all(
        b["mean"] > a["mean"] for a, b in zip([record["before"], *record["accepted"]], record["accepted"])
    )
    manual = deepcopy(seed)
    manual["body"].update(record["adjustments"])
    assert manual == result and "head" not in record["adjustments"]
    # A rear crop outside the file would cause an error if it were used to fit.
    test = deepcopy(layout)
    test["views"]["back"]["crop"][0] += 9000
    assert outline.refine(seed, test, src) == (result, record)
    front = deepcopy(layout)
    del front["views"]["side"]
    front["adjust"] = ["head", "depth", "upper_offset", "knee_offset", "hip_offset", "bust"]
    try:
        outline.refine(seed, front, src)
    except ValueError as err:
        assert "adjustable" in str(err)
    else:
        raise AssertionError("Allowed a front-only fit to change an unobserved depth")
    front["adjust"].append("hips")
    _, small = outline.refine(seed, front, src)
    assert set(small["adjustments"]) <= {"hips"} and set(small["before"]["outline"]) == {"front"}


if __name__ == "__main__":
    intervals()
    overshoot()
    study()
    print("ATELIER OUTLINE PASS", bpy.app.version_string)
