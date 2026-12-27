# SPDX-License-Identifier: GPL-3.0-or-later
"""Run as a Blender script. No add-on installation or external worker is needed."""
# ruff: noqa: E402

import json
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from astra_modeler.fit import shape
from astra_modeler.fit.guide import Guide
from astra_modeler.spec import Project
from astra_modeler.studio.options import proposed


def example(eyes=True):
    targets = []
    if eyes:
        for side in "LR":
            for count in [1, 3]:
                row = ["Face." + side + ".Eye." + k for k in ["Iris", "Sclera", "Light*"][:count]]
                targets.append(dict(ref="front", role="fit", match=row, goal="contour"))
    else:
        targets.append(dict(ref="front", role="fit", match=["Hair.*"], goal="contour"))
    return SimpleNamespace(part="eyes" if eyes else "hair", targets=targets, locks=["Crest"], config={})


class ShapeSettings(unittest.TestCase):
    def test_hair_selected_only(self):
        g = example(False)
        g.targets.append(dict(ref="other", role="report", match=["Hair.Wispy"], goal="contour"))
        targets, controls = shape.controls(g)
        self.assertEqual(len(targets), 1)
        self.assertEqual({c.lock for c in controls}, {"Crest"})
        self.assertEqual(
            {(c.key, c.axis) for c in controls}, {("tip", 0), ("tip", 2), ("width", None), ("bend", 0)}
        )
        g.targets[0]["match"] = ["Hair.Wispy"]
        with self.assertRaises(ValueError):
            shape.controls(g)

    def test_eyes_pairing(self):
        g = example()
        g.targets.append(dict(g.targets[0], role="report"))
        _, controls = shape.controls(g)
        self.assertEqual({c.key for c in controls}, set(shape.EYES))
        for i in (0, 1):
            other = deepcopy(g)
            other.targets[i]["role"] = "guard"
            with self.assertRaises(ValueError):
                shape.controls(other)
        g.targets[2]["ref"] = "side"
        with self.assertRaises(ValueError):
            shape.controls(g)

    def test_no_repeated_masks(self):
        for duplicate in [True, False]:
            g = example()
            if duplicate:
                g.targets.append(g.targets[0])
            else:
                g.targets[0]["match"] *= 2
            with self.assertRaises(ValueError):
                shape.controls(g)

    def test_explicit_locks_and_insufficient_landmarks(self):
        g = example()
        g.targets = g.targets[::2]
        self.assertEqual(
            {c.key for c in shape.controls(g)[1]}, {"spacing", "eye_height", "iris", "openness"}
        )
        g.config = dict(adjust=["eyes"])
        with self.assertRaises(ValueError):
            shape.controls(g)
        g.config = dict(adjust=["gaze", "openness"])
        _, controls = shape.controls(g)
        self.assertEqual([c.key for c in controls], ["gaze", "gaze", "openness"])
        raw = dict(face={"gaze": [0.98, -0.13], "openness": 1.17, "iris": 0.905})
        patch = shape.patch(raw, controls, [1, 0, 1])
        self.assertEqual(patch, {"face": {"gaze": [1, -0.13], "openness": 1.18}})

    def test_hair_protects_depth_neighbors_and_cumulative_controls(self):
        g = example(False)
        _, keys = shape.controls(g)
        locks = dict(
            Crest=dict(
                tip=[0.04, 0.0298192379, 0.20], width=1.48, bend=[0, 0.0621874973, 0.02917], taper=0.77
            ),
            Wispy=dict(width=0.70),
        )
        row = dict(name="A", part="head", hair=dict(locks=deepcopy(locks)))
        one = shape.patch(row, keys, [1, 1, 1, -0.5])
        updated = proposed(row, "hair", one)
        new = updated["hair"]["locks"]["Crest"]
        self.assertLessEqual(np.linalg.norm(np.subtract(new["tip"], locks["Crest"]["tip"])), 0.06)
        self.assertEqual(new["tip"][1], locks["Crest"]["tip"][1])
        self.assertEqual(new["bend"][1:], locks["Crest"]["bend"][1:])
        self.assertEqual(new["width"], 1.55)
        two = shape.patch(updated, keys, [0, 0, -0.2, 0], one)
        self.assertEqual(two["hair"]["locks"]["Crest"]["tip"], one["hair"]["locks"]["Crest"]["tip"])
        applied = proposed(row, "hair", two)
        self.assertEqual(applied["hair"]["locks"]["Wispy"], locks["Wispy"])
        self.assertEqual(applied["hair"]["locks"]["Crest"]["taper"], 0.77)
        self.assertEqual(row["hair"]["locks"], locks)
        self.assertEqual(one["hair"]["locks"]["Crest"]["width"], 1.55)

    def test_radius_boundary_rounding(self):
        _, keys = shape.controls(example(False))
        rng = np.random.default_rng(180)
        for i in range(300):
            xyz = rng.normal(size=3)
            xyz *= (0.32 - i * 1.0e-9) / np.linalg.norm(xyz)
            xyz[1] *= 1 - 1e-9
            raw = dict(hair=dict(locks=dict(Crest=dict(tip=xyz.tolist()))))
            step = [*rng.uniform(-1, 1, size=2), 0, 0]
            edits = shape.patch(raw, keys, step)
            if edits:
                tip = edits["hair"]["locks"]["Crest"]["tip"]
                self.assertLessEqual(np.linalg.norm(tip), 0.32)
                self.assertEqual(tip[1], xyz[1])
                self.assertLessEqual(np.linalg.norm(np.subtract(tip, xyz)), 0.06)
                self.assertFalse(np.array_equal(tip, xyz))
        raw = dict(hair=dict(locks=dict(Crest=dict(tip=[0, 0.32, 0]))))
        self.assertEqual(shape.patch(raw, keys, [1, 1, 0, 0]), {})

    def test_response_finiteness(self):
        _, keys = shape.controls(example(False))
        for values in [[0], [0, 0, float("nan"), 0], [1, float("inf"), 0, 0]]:
            with self.assertRaises(ValueError):
                shape.patch({}, keys, values)

    def test_never_assume_unsupported_parts(self):
        g = example()
        g.part = "costume"
        with self.assertRaises(ValueError):
            shape.controls(g)

    def test_traced_source_binding(self):
        project = Project.load(ROOT / "astra_modeler/demo/character/project.json")
        target = dict(
            id="Iris",
            ref="face",
            match="Face.R.Eye.Iris",
            roi=[300, 380, 60, 70],
            source=dict(polygon=[[311, 390], [315, 390], [315, 398], [311, 398]]),
        )
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "guide.json"

            def load(t, **opts):
                raw = dict(format="astra-fit-1", part="eyes", targets=[t], **opts)
                path.write_text(json.dumps(raw))
                return Guide(project, path)

            g = load(target)
            self.assertEqual(g.masks["Iris"].sum(), 45)
            self.assertTrue(g.masks["Iris"][10:19, 11:16].all())
            alternative = deepcopy(target)
            alternative["source"]["polygon"][0][0] += 1
            self.assertNotEqual(load(alternative).stamp, g.stamp)
            self.assertNotEqual(load(target, adjust=["iris"]).stamp, g.stamp)
            for invalid in [
                dict(ignore=[[311, 390, 2, 2]]),
                dict(min_pixels=60),
                dict(source=dict(polygon=[[20, 381], [307, 400], [307, 420]])),
                dict(source=dict(target["source"], colors=["101010"])),
            ]:
                with self.assertRaises(ValueError):
                    load(dict(target, **invalid))


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]], exit=False).result.wasSuccessful() or sys.exit(1)
