# SPDX-License-Identifier: GPL-3.0-or-later
"""Run inside Blender. Check orientation, visibility gates, and independent evidence of depth."""

import sys
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from astra_modeler.character.face import Sculpt
from astra_modeler.fit import clearance, depth, shape, turn
from astra_modeler.projection import Camera, basis

ROW = dict(
    name="Test",
    part="figure",
    scale=1.32,
    origin=[-0.2, 0.001, 1.9],
    rotate=[12, -24, 61],
    outfit=dict(head_turn=[11, 7, -14]),
)


def config(yaw=65, front=0, part="face", matches=("Face.*", "Face.Head"), pitch=0):
    axes = depth.local_basis(ROW)
    refs = ["front", "angled"]
    labels = dict(zip(refs, matches))
    guide = SimpleNamespace(
        part=part,
        depth=True,
        config={},
        locks=["Crest", "Parting"],
        targets=[
            dict(id=k, ref=k, role=role, goal="contour", match=[labels[k]])
            for k, role in zip(refs, ("guard", "fit"))
        ],
        views={k: dict(rgb=np.full((8, 8, 3), i, np.uint8)) for i, k in enumerate(refs)},
        frames={
            k: dict(camera=dict(view=turn.camera_view(y, p, axes)))
            for k, y, p in zip(refs, (front, yaw), (0, pitch))
        },
    )
    return guide


class Views(unittest.TestCase):
    def test_level_drawing(self):
        frames = [
            dict(yaw=y, pitch=0, levels=dict(eyes=512, nose=560, chin=1050)) for y in turn.PRESETS["sheet"]
        ]
        data = dict(region="head", size=1024, columns=3, rows=2, frames=frames)
        ja = turn.brief(data, japanese=True)
        en = turn.brief(data)
        self.assertIn("目 50.0%、鼻 54.7%", ja)
        self.assertNotIn("あご 102", ja)
        self.assertNotIn("見下ろします", ja)
        self.assertIn("3枚目　横顔（顔は画面の左を向きます）　水平角 +90度、仰角 0度", ja)
        self.assertIn("5枚目　横顔（顔は画面の右を向きます）", ja)
        self.assertIn("6. back, camera yaw +180 degrees", en)
        self.assertNotIn("blank.", en)

    def test_elevated_drawing(self):
        angles = [-175, 44, 16, 0, -11, 90, -57, 134, -180]
        frames = [dict(yaw=y, pitch=-8.5, levels={}) for y in angles]
        data = dict(region="whole", size=256, columns=5, rows=2, frames=frames)
        ja = turn.brief(data, japanese=True)
        en = turn.brief(data)
        self.assertIn("頭頂から足元までの全身", ja)
        self.assertIn("斜め後ろ（顔は画面の右奥を向きます）", ja)
        self.assertIn("下から見上げます", ja)
        self.assertNotIn("高さの目安", ja)
        self.assertIn("余った枠", ja)
        self.assertNotIn("Suggested heights", en)
        self.assertIn("in batches", en)
        self.assertIn("rear oblique, facing image left", en)
        self.assertEqual(ja.count("仰角 -8.5度"), len(angles))
        for i, yaw in enumerate(angles, 1):
            self.assertIn(f"{i}枚目　" + turn.direction(yaw, True), ja)

    def test_locked_head(self):
        center, axes, width = turn.framing(ROW, "head", None, None)
        frames = {}
        for i, (yaw, pitch) in enumerate(((0, 0), (72, 35), (-33, -12), (90, 0), (-90, 0), (180, 0))):
            view = turn.camera_view(yaw, pitch, axes)
            np.testing.assert_allclose(basis(view) @ axes, basis(dict(yaw=yaw, pitch=pitch)), atol=1e-6)
            cam = Camera(view, center, 256 / width, 256, 256, 20)
            self.assertTrue(np.allclose(cam.project(np.asarray([center])), [128, 128]))
            frames[str(i)] = dict(camera=cam.record())
            if not pitch:
                pts = turn.guides(cam, center, axes, ROW["scale"], ROW, "head")
                self.assertEqual(list(sorted(pts, key=pts.get)), ["eyes", "nose", "mouth", "chin"])
                self.assertAlmostEqual(pts["chin"], 256 * (0.5 + 0.572 / 1.76), places=3)
        views = depth.describe(ROW, frames)
        self.assertAlmostEqual(views["1"]["yaw"], 72, places=4)
        self.assertAlmostEqual(views["1"]["pitch"], 35, places=4)
        self.assertAlmostEqual(views["2"]["yaw"], -33, places=4)

    def test_whole_blank_and_fixed(self):
        a = turn.framing({}, "whole", None, None)
        self.assertEqual(a[0], [0, 0, 5])
        self.assertEqual(a[2], 10.8)
        for points in ([[0, 0, 0], [0, 0, 10]], [[0, 0, 0], [3, 5, 18]]):
            c, _, d = turn.framing({"part": "figure"}, "whole", np.asarray(points), 10.8)
            self.assertEqual((c, d), (a[0], a[2]))

    def test_accessory_padding(self):
        points = np.array([[0.0, 0.0, 1.1], [1.0, 1.0, 0.0], [5.0, 1.0, -7.0]])
        width = turn.head_span(points, [0, 0, 0], np.eye(3), 0, 1, 1.76)
        self.assertAlmostEqual(width, 2.1 * np.sqrt(2))
        self.assertGreater(
            turn.head_span(np.array([[1.0, 0.0, 1.0]]), [0, 0, 0], np.eye(3), 45, 1, 1.76), 2.95
        )

    def test_limits(self):
        self.assertEqual(len(turn.directions("spin", None, 724)), 24)
        for angles, size in (
            ([0], 512),
            ([0, 2, 0], 256),
            ([-180, 180], 256),
            ([0, -181], 512),
            (list(range(25)), 256),
            (None, 725),
            ([0, 15], 1025),
            ([True, 2], 180),
        ):
            with self.subTest(angles=angles, size=size), self.assertRaises(ValueError):
                turn.directions("spin", angles, size)
        self.assertEqual([turn.name(y) for y in [0, 90, -90, -180]], ["front", "p090", "m090", "back"])

    def test_no_weak_view_pair(self):
        for setup in (
            dict(yaw=54),
            dict(yaw=106),
            dict(yaw=60, pitch=36),
            dict(front=26),
            dict(yaw=41, front=23, part="hair", matches=("Hair.Crest", "Hair.*")),
        ):
            with self.subTest(setup=setup), self.assertRaises(ValueError):
                depth.configure(ROW, config(**setup))
        for role in ("guard", "report"):
            guide = config()
            guide.targets[1]["role"] = role
            with self.assertRaises(ValueError):
                depth.configure(ROW, guide)
        guide = config()
        guide.views["angled"] = deepcopy(guide.views["front"])
        with self.assertRaisesRegex(ValueError, "different images"):
            depth.configure(ROW, guide)

    def test_required_common_feature(self):
        for part, features in (
            ("eyes", ("Face.L.Eye.Iris", "Face.R.Eye.Iris")),
            ("eyes", ("Face.L.Eye.Iris", "Face.L.Eye.Sclera")),
            ("hair", ("Hair.Crest", "Hair.Parting")),
            ("face", ("Face.Head", "Face.Mouth")),
        ):
            with self.subTest(part=part, features=features), self.assertRaises(ValueError):
                depth.configure(ROW, config(part=part, matches=features))
        guide = config(part="hair", matches=("Hair.Crest", "Hair.*"), yaw=-35)
        info = depth.configure(ROW, guide)
        self.assertEqual(info["angled"], ["angled"])
        self.assertEqual(info["pairs"][0]["features"], ["Crest"])
        targets, controls = shape.controls(guide)
        self.assertEqual([t["id"] for t in targets], ["angled"])
        row = dict(ROW, hair=dict(locks=dict(Crest=dict(tip=[0.11, 0.03, -0.12]))))
        change = shape.patch(row, controls, np.array([1.0, -0.65]))
        self.assertEqual(set(change["hair"]["locks"]), {"Crest"})
        self.assertEqual(change["hair"]["locks"]["Crest"]["tip"], [0.11, 0.085, -0.12])

    def test_face_bounds_and_surface(self):
        guide = config(yaw=55, front=25)
        depth.configure(ROW, guide)
        _, controls = shape.controls(guide)
        edit = shape.patch(ROW, controls, np.array([1, 1, 1]))
        self.assertEqual(set(edit["face"]), {"nose", "lip_depth", "chin_depth"})
        old = Sculpt(None, {})
        new = Sculpt(None, edit["face"])
        self.assertAlmostEqual(old.dims(-0.432)[1] - new.dims(-0.432)[1], 0.05, places=5)
        self.assertGreater(old.surface(0, -0.257) - new.surface(0, -0.257), 0.027)
        self.assertGreater(old.surface(0, -0.148) - new.surface(0, -0.148), 0.01)
        for name, val in (("lip_depth", 0.036), ("eye_depth", -0.036), ("chin_depth", 0.056)):
            with self.assertRaises(ValueError):
                Sculpt(None, {name: val})

    def test_eye_depth_does_not_change_gaze(self):
        key = "Face.L.Eye.Iris"
        guide = config(yaw=-51, part="eyes", matches=(key, key))
        depth.configure(ROW, guide)
        _, controls = shape.controls(guide)
        change = shape.patch(ROW, controls, np.array([-0.75]))
        self.assertEqual(change, {"face": {"eye_depth": -0.0225}})
        guide.config["adjust"] = ["gaze"]
        with self.assertRaises(ValueError):
            depth.configure(ROW, guide)


class Clearance(unittest.TestCase):
    def test_selection_and_bounds(self):
        row = {"hair": {"guides": [{}], "locks": {"Crest": {"tip": [0.3, 0, 0]}}}}
        self.assertEqual(
            clearance.selection(row, ["Hair.Crest", "R.Wave", "Custom01.Strand"]),
            (["Crest", "R.Wave", "Custom01.Strand"], {"R"}, {0}),
        )
        for labels in ([], ["Crest", "Hair.Crest"], ["Custom02.Strand"], ["R.Unrelated"], ["Hair.*"]):
            with self.assertRaises(ValueError):
                clearance.selection(row, labels)
        self.assertEqual(
            clearance.offset(row, "Crest", 0.05), dict(tip=[0.3, 0.05, 0], bend=[0, 0.0325, 0])
        )
        self.assertIsNone(clearance.offset(row, "Crest", 0.2))

    def test_vetoes(self):
        def data(ratio, extra):
            return dict(
                checks={"shape": "pass"},
                visibility=[
                    dict(side="L", yaw=90, bare=48, ratio=ratio),
                    dict(side="L", yaw=62, pitch=15, bare=65, ratio=extra),
                ],
            )

        base = data(0.55, 0.97)
        new = data(0.85, 0.97)
        hair = np.zeros((64, 64), bool)
        hair[20:40, 8:56] = True

        def compare(after, mask=hair, rig=True):
            return clearance.compare(base, after, [(90, 0)], hair, mask, rig)["reasons"]

        self.assertEqual(compare(new), [])
        self.assertEqual(compare(data(0.55, 1.0)), ["no_gain"])
        self.assertEqual(compare(data(0.90, 0.93)), ["visibility_loss"])
        self.assertEqual(compare(new, rig=False), ["rig_changed"])
        self.assertEqual(compare(new, np.roll(hair, 1, axis=0)), ["front_changed"])
        new["visibility"][1]["bare"] = 11
        self.assertEqual(compare(new), ["visibility_missing"])
        new["checks"]["shape"] = "fail"
        self.assertIn("checks_failed", compare(new))


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
        raise RuntimeError("Turnaround checks failed")
