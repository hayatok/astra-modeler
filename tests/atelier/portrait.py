# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the second camera, holdouts, gaze isolation and optional real drawings."""

import json
import sys
from copy import deepcopy
from pathlib import Path

import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from astra_modeler.atelier import measure, portrait
from astra_modeler.atelier.geometry import Proportions
from astra_modeler.atelier.settings import resolve
from astra_modeler.spec import read

EXAMPLES = ROOT / "examples/atelier"


def rejected(data):
    try:
        measure.guide(dict(format=measure.FORMAT, portrait=data))
    except ValueError:
        return
    raise AssertionError(data)


def check(name):
    src = resolve(read(EXAMPLES / (name + ".json")))
    angle = dict(yaw=21.6, pitch=7, roll=-8.5, scale=4.2, offset=[281, 363])
    space = Proportions(src["body"], src["sculpt"], src["outfit"]["sleeve"])
    predicted = portrait.project(space, src["face"], portrait.MARKS, angle)
    p = dict(
        crop=[0, 0, 640, 692],
        marks=dict(zip(portrait.MARKS, predicted.round(3).tolist())),
        yaw=18,
        pitch=4,
        check=["pupil.L", "pupil.R"],
    )
    cfg = resolve({**src, "face": {}})
    original = deepcopy(cfg)
    layout = measure.guide(dict(format=measure.FORMAT, portrait=p))
    fitted, data = measure.solve(cfg, layout, apply=True)
    a = data["portrait"]
    assert cfg == original and data["applied"] and not data["body_applied"]
    assert a["proposal"]["rms_px"] < a["before"]["rms_px"]
    assert a["proposal"]["holdout_rms_px"] < a["before"]["holdout_rms_px"]
    assert {**cfg, "face": fitted["face"]} == fitted
    if name == "nagi":
        # A reserved mark cannot affect pose, scale, regularization, proposals or limits.
        other = deepcopy(layout)
        other["portrait"]["marks"]["pupil.L"] = [44, 97]
        other["portrait"]["marks"]["pupil.R"] = [230, 325]
        alternative, trial = measure.solve(cfg, other, apply=True)
        assert fitted == alternative
        assert a["camera"] == trial["portrait"]["camera"]
        assert a["proposal"]["holdout_rms_px"] < trial["portrait"]["proposal"]["holdout_rms_px"] - 50
        # Independent check of the projected scene camera, also in landscape.
        scene = bpy.context.scene
        obj = bpy.data.objects.new("Facial test", bpy.data.cameras.new("Second lens"))
        scene.collection.objects.link(obj)
        scene.render.resolution_percentage = 100
        origin, unit = portrait.anchor(space)
        coords = portrait.coordinates(space, src["face"])
        for w, h in ((640, 692), (702, 621)):
            cell = dict(p, camera=angle, crop=[0, 0, w, h])
            portrait.closeup(scene, obj, cell, src)
            bpy.context.view_layer.update()
            for key, pt in coords.items():
                point = world_to_camera_view(scene, obj, Vector(origin + unit * pt))
                np.testing.assert_allclose([point.x * w, (1 - point.y) * h], p["marks"][key], atol=0.003)
        rejected({**p, "check": ["nose"]})
        rejected({**p, "camera": dict(angle, scale=-1)})
        rejected({**p, "gaze": 1.1})
        rejected({**p, "yaw": float("nan")})
        rejected({**p, "adjust": ["brow_level"] * 2})
        rejected({**p, "marks": dict(p["marks"], chin=[-20, 220])})
        rejected({**p, "check": ["pupil.L", "pupil.R", "rim.R", "rim.L"], "gaze": "fit"})

    def summary(r):
        return {k: [r[v][k] for v in ("before", "proposal")] for k in ("rms_px", "holdout_rms_px")}

    record = {"synthetic": summary(a)}
    path = EXAMPLES / (name + "-portrait.json")
    if path.exists():
        layout = measure.guide(read(path))
        proposal, report = measure.solve(src, layout, apply=True)
        r = report["portrait"]
        locked = measure.registered(layout, report)
        assert (
            locked["portrait"]["camera"] == r["camera"]
            and locked["portrait"]["gaze"] == r["gaze"]["proposal"]
        )
        assert "gaze" not in proposal["face"] and {**src, "face": proposal["face"]} == proposal
        assert r["proposal"]["rms_px"] < r["before"]["rms_px"]
        assert r["proposal"]["holdout_rms_px"] < r["before"]["holdout_rms_px"]
        if name == "rei":
            # Test the gaze solve with perturbed unused pupil coordinates too.
            new = deepcopy(layout)
            new["portrait"]["marks"]["pupil.R"] = [2, 5]
            manual, result = measure.solve(src, new, apply=False)
            assert manual == src
            r2 = result["portrait"]
            assert (
                r2["camera"] == r["camera"]
                and r2["settings"] == r["settings"]
                and r2["gaze"]["proposal"] == r["gaze"]["proposal"]
            )
            assert r2["gaze"]["active"] == 0
            g = measure.guide(locked)
            _, stats = measure.solve(src, g, apply=False)
            assert stats["portrait"]["camera"] == r["camera"]
        record.update(measured=summary(r), camera=r["camera"], bounds=r["bounds"], gaze=r["gaze"])
    print(name, record, flush=True)
    return record


if __name__ == "__main__":
    results = {name: check(name) for name in ("nagi", "rei", "sora", "mei", "yura")}
    if "--" in sys.argv and sys.argv[sys.argv.index("--") + 1 :]:
        Path(sys.argv[-1]).write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print("Passed orthographic camera, pose isolation, unobserved points and portrait fitting")
