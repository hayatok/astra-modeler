# SPDX-License-Identifier: GPL-3.0-or-later
"""blender -b --factory-startup --python-exit-code 1 -P tests/fit/blender.py

Set ASTRA_TEST_CV_PYTHON to an absolute venv interpreter for the real OpenCV round trip.
"""

import os
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from astra_modeler.fit import capture, proposal
from astra_modeler.fit.backend import Backend, Native
from astra_modeler.fit.guide import Guide, manual_runs
from astra_modeler.fit.measure import batch, measure, swatches
from astra_modeler.images import png
from astra_modeler.observe import dump
from astra_modeler.projection import Camera
from astra_modeler.registration import reference_key
from astra_modeler.spec import Project, digest

CV = os.environ.get("ASTRA_TEST_CV_PYTHON")
SAMPLE = ROOT / "astra_modeler/demo"
SPEC = dict(id="field", roi=[2, 3, 48, 36], goal="center", min_pixels=8, tolerance=2)
VALID = np.ones((36, 48), bool)
A = np.zeros_like(VALID)
A[12:20, 13:23] = True
B = np.roll(A, (3, -4), axis=(0, 1))


class Measurements(unittest.TestCase):
    def test_centers_and_tolerance(self):
        m = measure(A, B, VALID, SPEC, Native)
        self.assertEqual(m["target_center_px"], [20.0, 19.0])
        self.assertEqual(m["delta_px"], [4.0, -3.0])
        self.assertEqual(m["center_px"], 5.0)
        self.assertAlmostEqual(m["iou"], 30 / 130)
        self.assertEqual(m["outside"], 50)
        m = measure(A, A, VALID, SPEC, Native)
        for key in ("center_px", "contour_px", "p95_px"):
            self.assertEqual(m[key], 0)
        for key in ("iou", "f1"):
            self.assertEqual(m[key], 1)

    def test_missing_clipped_ignored(self):
        m = measure(A, np.zeros_like(A), VALID, SPEC, Native)
        self.assertEqual(m["issues"], ["model_too_small"])
        self.assertIsNone(m["center_px"])
        self.assertIsNone(m["iou"])
        valid = VALID.copy()
        valid[11:14, 15:18] = False
        m = measure(A & valid, B & valid, valid, SPEC, Native)
        self.assertIn("target_clipped", m["issues"])
        m = measure(A & valid, B & valid, valid, dict(SPEC, goal="contour"), Native)
        self.assertEqual(m["status"], "measured")
        self.assertIn("target_clipped", m["warnings"])
        m = measure(VALID, A, VALID, dict(SPEC, goal="contour"), Native)
        self.assertIn("target_no_boundary", m["issues"])

    def test_crop_removes_artificial_edges(self):
        a, b = VALID.copy(), VALID.copy()
        a[:, 24:] = False
        b[:, 27:] = False
        stats = measure(a, b, VALID, dict(SPEC, goal="contour"), Native)
        self.assertEqual(stats["contour_px"], 3)
        self.assertEqual(stats["f1"], 0)
        self.assertEqual(stats["p95_px"], 3)
        other = measure(a, b, VALID, dict(SPEC, goal="contour", tolerance=3), Native)
        self.assertEqual(other["f1"], 1)

    def test_palette_no_integer_overflow(self):
        photo = np.full((2, 3, 3), 255, np.uint8)
        photo[1, 0] = 0
        mask = swatches(photo, dict(samples=[[0, 1]], radius=8))
        self.assertEqual(mask.sum(), 1)
        self.assertTrue(mask[1, 0])

    def test_occluded_iris(self):
        info = measure(A, B, VALID, SPEC, Native)
        capture.require_visibility(
            info, dict(visible=6, bare=8, ratio=0.75, blocked={"Hair.Crest": 2}), 0.75
        )
        self.assertEqual(info["status"], "measured")
        capture.require_visibility(
            info, dict(visible=3, bare=8, ratio=0.375, blocked={"Hair.Crest": 5}), 0.75
        )
        self.assertEqual(info["status"], "unmeasurable")
        self.assertIn("iris_occluded", info["issues"])
        self.assertIsNone(info["delta_px"])

    @unittest.skipUnless(CV, "Specify ASTRA_TEST_CV_PYTHON")
    def test_stability_worker(self):
        cv = Backend("opencv", CV, stability=True)
        stats, _ = cv.run(
            [SPEC, dict(SPEC, id="extra", role="report")],
            dict(model0=A, valid0=VALID, target0=A, model1=A, valid1=VALID, target1=A),
        )
        self.assertNotIn("shifts", stats["extra"])
        shifts = stats["field"]["shifts"]
        self.assertEqual(len(shifts), 9)
        self.assertEqual(shifts[4]["center_px"], 0)
        self.assertEqual(shifts[4]["iou"], 1)
        self.assertAlmostEqual(shifts[0]["center_px"], 2**0.5)
        self.assertEqual(shifts[-1]["offset"], [1, 1])
        with self.assertRaises(ValueError):
            Backend("builtin", stability=True)

    def test_roundtrip_piece_ids(self):
        ids = np.array([[0, 1, 256, 509, 65535, 0xFFFFFF]], np.int32)
        rgb = capture.encode(ids).astype(np.int32)
        np.testing.assert_array_equal(ids, rgb[:, :, 0] + 256 * rgb[:, :, 1] + 65536 * rgb[:, :, 2])
        self.assertEqual(
            capture.select(["", "Hair.Crest", "Face.Head"], ["Hair.*"]).tolist(), [False, True, False]
        )
        with self.assertRaises(ValueError):
            capture.select(["", "Hair.Crest"], ["Hair.*", "Eyes.*"])

    def test_spans(self):
        self.assertEqual(manual_runs([0, 1, 6, 3], (3, 3)).sum(), 4)
        for runs in ([0], [0, 0], [-1, 1], [4, 2, 5, 3], [0, 3, 3, 7], [True, 3], [3, 1.5]):
            with self.assertRaises(ValueError):
                manual_runs(runs, (3, 3))

    def test_backend_explicit_failure(self):
        for path in (None, "python", "//relative/python"):
            with self.assertRaises(ValueError):
                Backend("opencv", path)
        with self.assertRaises(ValueError):
            Backend("auto")
        with self.assertRaisesRegex(ValueError, "opencv backend"):
            batch(
                [dict(SPEC, source=dict(hsv=[[[1, 2, 3], [4, 5, 6]]]))],
                dict(model0=A, valid0=VALID, rgb0=np.zeros((36, 48, 3), np.uint8)),
                Native,
            )
        with patch("subprocess.run", side_effect=__import__("subprocess").TimeoutExpired("python", 120)):
            with self.assertRaisesRegex(RuntimeError, "two minutes"):
                Backend("opencv", str(Path(__file__).resolve())).run([], {})

    @unittest.skipUnless(CV, "Specify ASTRA_TEST_CV_PYTHON")
    def test_worker_parity(self):
        rng = np.random.default_rng(311)
        specs = []
        arrays = {}
        for i in range(40):
            im = rng.random(VALID.shape) < rng.uniform(0.02, 0.92)
            if i == 0:
                # Two equal-sized islands, first has merging spans.
                im[:] = False
                im[4, 2] = True
                im[4, 4] = True
                im[5, 2:5] = True
                im[4, 10:15] = True
            rgb = np.where(im[:, :, None], np.uint8([16, 32, 48]), np.uint8([210, 230, 250]))
            valid = (rng.random(VALID.shape) > 0.015) if i else VALID
            specs.append(
                dict(
                    SPEC,
                    id="t" + str(i),
                    goal="contour",
                    min_pixels=2,
                    source=dict(colors=["102030"], radius=2, largest=i % 2 == 0, close=i % 4),
                )
            )
            arrays.update({f"valid{i}": valid, f"model{i}": np.roll(im, 3, 1), f"rgb{i}": rgb})
        old, targets = Backend("builtin").run(specs, arrays)
        cv = Backend("opencv", CV)
        new, actual = cv.run(specs, arrays)
        self.assertNotIn("cv2", sys.modules)
        self.assertIn("opencv", cv.info)
        for k, mask in targets.items():
            np.testing.assert_array_equal(mask, actual[k])
        for k, v in old.items():
            for field, value in v.items():
                if isinstance(value, float):
                    self.assertAlmostEqual(value, new[k][field], delta=0.00002, msg=(k, field))
                else:
                    self.assertEqual(value, new[k][field])

    @unittest.skipUnless(CV, "Specify ASTRA_TEST_CV_PYTHON")
    def test_grabcut_hsv(self):
        rgb = np.where(A[:, :, None], np.uint8([235, 35, 35]), np.uint8([40, 65, 188]))
        arrays = dict(model0=A, rgb0=rgb, valid0=VALID)
        source = dict(
            hsv=[[[0, 130, 130], [7, 255, 255]]],
            grabcut=dict(
                foreground=[[i, 15] for i in range(15, 20)],
                background=[[i, 7] for i in range(15, 20)],
                iterations=2,
            ),
        )
        cv = Backend("opencv", CV)
        for _ in range(2):
            data, masks = cv.run([dict(SPEC, source=source)], arrays)
            np.testing.assert_array_equal(masks["target0"], A)
            self.assertEqual(data["field"]["iou"], 1)

    @unittest.skipUnless(CV, "Specify ASTRA_TEST_CV_PYTHON")
    def test_lyra_masks(self):
        project = Project.load(SAMPLE / "character/project.json")
        for name in ["hair", "eyes"]:
            g1, g2 = [Guide(project, SAMPLE / "fit" / (name + ".json")) for _ in range(2)]
            models = {k: v.copy() for k, v in g1.valid.items()}
            g1.evaluate(models, Backend("builtin"))
            g2.evaluate(models, Backend("opencv", CV))
            for k, mask in g1.masks.items():
                np.testing.assert_array_equal(mask, g2.masks[k])


class References(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.image = self.folder / "設計.png"
        image = np.zeros((52, 68, 3), np.uint8)
        image[9:45, 6:54, 0] = A * 255
        png(self.image, image)
        self.ref = dict(
            id="face",
            view="front",
            image=self.image.name,
            crop=[4, 6, 57, 42],
            center=[0, 0, 0],
            scale=20,
            dimensions=[68, 52],
        )
        self.path = self.folder / "guide.json"
        self.spec = dict(
            format="astra-fit-1",
            part="eyes",
            targets=[
                dict(
                    id="iris",
                    ref="face",
                    match="Face.R.Eye.Iris",
                    roi=SPEC["roi"],
                    source=dict(samples=[[16, 16]], radius=1),
                    goal="center",
                )
            ],
        )
        self.count = len(bpy.data.images)

    def tearDown(self):
        self.assertEqual(self.count, len(bpy.data.images))

    def project(self):
        return Project(dict(references=[self.ref]), self.folder)

    def guide(self, **kw):
        dump(self.path, self.spec)
        return Guide(self.project(), self.path, **kw)

    def test_reference_crop(self):
        g = self.guide()
        self.assertEqual(g.targets[0]["source"]["samples"], [[14, 13]])
        stats = g.evaluate({"iris": B}, Backend("builtin"))
        self.assertEqual(stats["iris"]["delta_px"], [4, -3])
        g.views["face"]["rgb"][:] = 0
        stats = g.evaluate({"iris": A}, Backend("builtin"))
        self.assertEqual(stats["iris"]["iou"], 1)

    def test_mask_and_corrections(self):
        t = self.spec["targets"][0]
        t["source"] = dict(mask=self.image.name, sha256=digest(self.image))
        g = self.guide()
        np.testing.assert_array_equal(g.masks["iris"], A)
        path = self.folder / "edits.json"
        dump(path, dict(format="astra-fit-masks-1", stamp=g.stamp, masks={"iris": [0, 10]}))
        corrected = self.guide(corrections=path)
        self.assertEqual(corrected.edited, ["iris"])
        self.assertEqual(corrected.masks["iris"].sum(), 10)
        self.assertIn(
            "target_clipped", corrected.evaluate({"iris": B}, Backend("builtin"))["iris"]["issues"]
        )
        t["tolerance"] = 4
        with self.assertRaisesRegex(ValueError, "stale"):
            self.guide(corrections=path)
        t["source"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "changed"):
            self.guide()

    def test_camera_lock(self):
        self.ref["fit"] = "bounds"
        with self.assertRaisesRegex(ValueError, "lock"):
            self.guide()
        record = dict(
            reference_key=reference_key(self.project(), self.ref),
            camera=Camera("front", [0.2, 0, 0], 35, 57, 42, 2).record(),
        )
        path = self.folder / "alignment.json"
        dump(path, dict(face=record))
        g = self.guide(lock=path)
        self.assertEqual(g.frames["face"]["camera"]["scale"], 35)
        self.assertNotIn("distance", g.frames["face"]["camera"])
        for field, wrong in (("width", 59), ("view", "right")):
            change = deepcopy(record)
            change["camera"][field] = wrong
            dump(path, dict(face=change))
            with self.assertRaisesRegex(ValueError, "changed"):
                self.guide(lock=path)
        dump(path, dict(face=record))
        self.ref["crop"][0] += 1
        with self.assertRaisesRegex(ValueError, "stale"):
            self.guide(lock=path)

    def test_trust(self):
        original = deepcopy(self.ref)
        for changes in [
            dict(trust="generated", status="accepted", purpose="measurement", camera_confirmed=True),
            dict(status="pending"),
            dict(status="rejected"),
            dict(purpose="structure"),
            dict(isolated=True),
        ]:
            self.ref = {**original, **changes}
            with self.assertRaisesRegex(ValueError, "accepted original"):
                self.guide()

    def test_invalid_guide(self):
        original = deepcopy(self.spec)
        field = original["targets"][0]
        for extra in [
            dict(roi=[-1, 1, 15, 15]),
            dict(match="*"),
            dict(ignore=[[0, 0, 57, 42]]),
            dict(id="../escape"),
            dict(source=dict(colors=["00dbzz"], radius=2)),
            dict(source=dict(hsv=[[[190, 4, 4], [200, 5, 5]]])),
            dict(
                source=dict(
                    samples=[[2, 4]],
                    radius=2,
                    grabcut=dict(foreground=[[3, 4]] * 5, background=[[5, 6]] * 5),
                )
            ),
            dict(source=dict(samples=[[2, 4]], radius=3), ignore=[[0, 0, 5, 6]]),
            dict(role="train"),
            dict(tolerance=True),
            dict(min_pixels=1),
        ]:
            self.spec = {**original, "targets": [{**field, **extra}]}
            with self.assertRaises(ValueError, msg=str(extra)):
                self.guide()
        for extra in [
            dict(adjust=["spacing", "spacing"]),
            dict(locks=["Crest"]),
            dict(targets=[field, field]),
            dict(limits=dict(gain_px=0)),
            dict(python="/tmp/unknown"),
        ]:
            self.spec = {**original, **extra}
            with self.assertRaises(ValueError, msg=str(extra)):
                self.guide()


class Modeling(unittest.TestCase):
    def test_eye_solution_with_transforms(self):
        row = dict(
            part="figure",
            rotate=[3, 2, -8],
            scale=1.6,
            origin=[0.5, -0.3, 0.4],
            outfit=dict(head_turn=[3, -4, 11]),
        )
        goal = dict(spacing=0.97, eye_height=-0.01)
        old = proposal.facial_points(row, {}, [3, -4, 11])
        new = proposal.facial_points(row, goal, [3, -4, 11])
        cam = Camera("front", [0.5, 0, 14], 400, 700, 700, 20)
        frames = {"f": {"camera": {k: v for k, v in cam.record().items() if k != "distance"}}}
        targets = []
        stats = {}
        for name in proposal.IRISES:
            targets.append(dict(role="fit", goal="center", id=name, match=[name], ref="f"))
            stats[name] = dict(delta_px=(cam.project(new[name]) - cam.project(old[name])).tolist())
        g = SimpleNamespace(adjust=["spacing", "eye_height"], frames=frames, targets=targets)
        step, issue = proposal.eye_step(row, g, stats)
        self.assertIsNone(issue)
        for k, v in goal.items():
            self.assertAlmostEqual(step["face"][k], v, delta=0.004)
        self.assertNotIn("gaze", step["face"])
        targets[0]["role"] = "guard"
        self.assertFalse(proposal.eye_step(row, g, stats)[0])

    def test_fringe_direction_visibility_and_conflict(self):
        camera = dict(view="front", center=[0, 0, 0], scale=100, width=48, height=36)
        t = dict(id="a", ref="f", role="fit", goal="contour")
        g = SimpleNamespace(
            frames={"f": {"camera": camera}}, masks={"a": A}, valid={"a": VALID}, locks=["Crest"]
        )
        b = np.roll(A, 5, axis=0)
        owners = b.astype(int)
        edges = proposal.fringe(dict(scale=2), g, t, b, owners, ["", "Hair.Crest"])
        self.assertAlmostEqual(edges["Crest"]["dz"], 0.025)
        self.assertFalse(proposal.fringe({}, g, t, b, owners, ["", "Hair.Comma"]))
        g.targets = [t, dict(t, id="b")]
        stats = {"a": {"fringe": edges}, "b": {"fringe": {"Crest": {"dz": -0.04}}}}
        self.assertFalse(proposal.hair_step({}, g, stats)[0])
        g.targets[1]["role"] = "report"
        self.assertTrue(proposal.hair_step({}, g, stats)[0])

    def test_flow_observable_axes_and_conflict(self):
        t = dict(id="x", ref="a", role="fit", goal="contour")
        camera = dict(view="front", center=[0, 0, 0], scale=200, width=120, height=120)
        guide = SimpleNamespace(
            frames={k: {"camera": camera} for k in ("a", "b")}, locks=["Crest"], targets=[t]
        )
        row = dict(scale=2, hair={"locks": {"Crest": {"tip": [0, 0.04, 0]}}})
        stats = {"x": {"flow": {"Crest": dict(delta_px=[8, 30], axis=[1, 0])}}}
        patch, issue = proposal.flow_step(row, guide, stats)
        self.assertIsNone(issue)
        self.assertTrue(np.allclose(patch["hair"]["locks"]["Crest"]["tip"], [0.02, 0.04, 0.0]))
        guide.targets.append(dict(t, id="y", ref="b"))
        stats["y"] = {"flow": {"Crest": dict(delta_px=[7, -4], axis=[0, 1])}}
        patch, issue = proposal.flow_step(row, guide, stats)
        self.assertIsNone(issue)
        self.assertTrue(np.allclose(patch["hair"]["locks"]["Crest"]["tip"], [0.02, 0.04, 0.01]))
        stats["y"] = {"flow": {"Crest": dict(delta_px=[-8, 0], axis=[1, 0])}}
        self.assertEqual(proposal.flow_step(row, guide, stats), ({}, "no_consistent_flow"))
        guide.targets[1]["role"] = "report"
        self.assertIsNone(proposal.flow_step(row, guide, stats)[1])
        stats["x"]["flow"]["Crest"] = dict(delta_px=[5, 1])
        guide.frames["a"]["camera"]["view"] = dict(yaw=88, pitch=0)
        self.assertFalse(proposal.flow_step(row, guide, stats)[0])

    def test_single_lock_fallback(self):
        targets = [dict(id=k, ref="one", role="fit", goal="contour") for k in ["a", "b"]]
        cam = dict(view="front", center=[0, 0, 0], scale=200, width=120, height=120)
        g = SimpleNamespace(
            frames={"one": {"camera": cam}}, flow=True, locks=["Crest", "Wispy", "Parting"], targets=targets
        )
        previous = {"hair": {"locks": {"LeftArc": {"tip": [0, 0, 0.02]}}}}
        a = {
            "flow": {
                k: dict(delta_px=[dx, 0], inliers=n, tracks=10)
                for k, dx, n in [("Crest", 6, 10), ("Wispy", 8, 9), ("Parting", 10, 4)]
            }
        }
        b = {"flow": {"Parting": a["flow"]["Parting"]}}
        item = dict(blocked=[], patch=previous, targets=dict(a=a, b=b))
        result = proposal.individual_steps({}, g, item, 2)
        self.assertEqual([v["id"] for v in result], ["r2-Wispy-half", "r2-Crest-half"])
        self.assertEqual(set(result[0]["patch"]["hair"]["locks"]), {"LeftArc", "Wispy"})
        self.assertEqual(set(previous["hair"]["locks"]), {"LeftArc"})
        g.locks = ["Crest"]
        self.assertEqual(proposal.individual_steps({}, g, item, 2), [])
        g.flow = False
        self.assertEqual(proposal.individual_steps({}, g, item, 2), [])

    def test_bounded_steps(self):
        face = proposal.bounded({}, {"face": {"spacing": 0.88, "eye_height": 0.036, "gaze": [1, -1]}}, 0.5)
        self.assertEqual(face["face"], dict(spacing=0.98, eye_height=0.0075, gaze=[0.09, -0.09]))
        row = {"hair": {"locks": {"Crest": {"tip": [0.21, 0.24, 0]}}}}
        tip = proposal.bounded(row, {"hair": {"locks": {"Crest": {"tip": [0.1, 0.2, 0.5]}}}}, 1)["hair"][
            "locks"
        ]["Crest"]["tip"]
        self.assertLessEqual(np.linalg.norm(tip), 0.32)
        self.assertEqual(tip[:2], [0.21, 0.24])
        # Only explicit two-axis tracking may move X. The authored depth is immutable.
        patch = {"hair": {"locks": {"Crest": {"tip": [0.1, 0.2, 0.5]}}}}
        tip = proposal.bounded(row, patch, 1, lateral=True)["hair"]["locks"]["Crest"]["tip"]
        self.assertLess(tip[0], 0.21)
        self.assertEqual(tip[1], 0.24)
        self.assertLessEqual(np.linalg.norm(tip), 0.32)
        self.assertLessEqual(np.linalg.norm(np.subtract(tip, [0.21, 0.24, 0])), 0.060001)
        self.assertEqual(row["hair"]["locks"]["Crest"]["tip"], [0.21, 0.24, 0])


if __name__ == "__main__":
    suite = unittest.main(argv=[sys.argv[0]], verbosity=2, exit=False)
    if not suite.result.wasSuccessful():
        raise AssertionError("Reference Fit tests failed")
