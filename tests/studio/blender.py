# SPDX-License-Identifier: GPL-3.0-or-later
"""blender -b --factory-startup --python-exit-code 1 -P tests/studio/blender.py"""

import copy
import os
import sys
import tempfile
import unittest
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, os.environ.get("ASTRA_TEST_ROOT", str(ROOT)))
import astra_modeler
from astra_modeler.character.construct import construct, layout
from astra_modeler.character.templates import recipe
from astra_modeler.motion import Changes
from astra_modeler.spec import Project, read
from astra_modeler.studio import design, optics, options, records, refs, session, ui
from astra_modeler.surface import briefs, stage

DEMO = Path(astra_modeler.__file__).parent / "demo" / "character" / "project.json"
C = bpy.context


def build(row):
    with Changes(C) as txn:
        construct(C, txn, [row])
        txn.commit()


class Plans(unittest.TestCase):
    def test_pair(self):
        project = Project.load(DEMO)
        with tempfile.TemporaryDirectory() as temp:
            briefs.plan(project, Path(temp), "face_pair", "face", ["face"])
            plan = read(Path(temp) / "requests.json")["reference_requests"][0]
            self.assertEqual(plan["view"]["yaw"], 45)
            self.assertIn("口角", plan["suggested_prompt"])
        item = dict(
            a="front",
            b="face",
            anchors=["l", "r"],
            points={"l": [10, 10, 42, 34], "r": [30, 10, 82, 34], "c": [20, 40, 62, 94]},
        )
        result = refs.pair(project, item)
        self.assertEqual(result["status"], "consistent")
        self.assertAlmostEqual(result["scale_to_a"], 0.5)
        item["points"]["c"][3] += 10
        self.assertEqual(refs.pair(project, item)["issues"], ["c"])
        self.assertIn("view_mismatch", refs.pair(project, {**item, "b": "side"})["issues"])
        item["points"]["c"][3] = 1024
        with self.assertRaises(ValueError):
            refs.pair(project, item)
        self.assertFalse(
            Project.measurable(
                dict(
                    kind="face_pair",
                    trust="generated",
                    purpose="measurement",
                    camera_confirmed=True,
                    status="accepted",
                )
            )
        )

    def test_locality(self):
        row = recipe(quality="draft")
        old = copy.deepcopy(row)
        for part in options.PARTS:
            for choice in options.choices(row, part)[1:]:
                self.assertNotEqual(choice["row"], row)
                layout(choice["row"])
        self.assertEqual(old, row)
        for patch in (
            dict(outfit={"head_turn": [10, 0, 0]}),
            dict(hair={"length": 3}),
            dict(redlines=[dict(match="Hair.Crest")]),
            dict(face={"normal_fit": None}),
        ):
            with self.assertRaises(ValueError):
                options.proposed(row, "eyes", patch)
        with self.assertRaises(ValueError):
            options.choices(row, "hair", {"candidates": [dict(id="Base", patch={})]})
        with self.assertRaises(ValueError):
            options.choices(row, "finish", {"candidates": [dict(id="../source", patch={})]})

    def test_lock_and_fork(self):
        row = recipe(part="head", quality="draft")
        row["hair"]["locks"] = {"Crest": {"fork": [0.046, 0, 0.023], "roll": 19}}
        g = layout(row)
        self.assertIn("Hair.CrestFork", g.pieces)
        row["hair"]["locks"] = {"Misspelt": {"width": 1}}
        with self.assertRaises(ValueError):
            layout(row)
        r = np.array([[0, 0.25, 0.2, 0.07], [0, 0.24, 0.1, 0.07], [0, 0.26, 0, 0.0]])
        r, _, _ = design.style_lock(
            r, 0, {"edges": [[-0.04, 0.04, 0.3], [-0.1, 0.2, 0.16], [0.03, 0.03, 0.02]]}
        )
        np.testing.assert_allclose(r[:, 1], [0.25, 0.24, 0.26])
        np.testing.assert_allclose(r[:, 3], [0.04, 0.15, 0])

    def test_redline(self):
        row = recipe(part="head", quality="draft", scale=1.2, origin=(9, 1, -4))
        row["rotate"] = [11, 16, 31]
        before = layout(row)
        key = "Hair.Crest"
        tip = before.pins[key + ".Tip"]
        ctr, span, axes = optics.axes(row, "front")
        point = ((np.array(tip) - ctr) @ axes[:, [0, 2]] * [1, -1] / span + 0.5) * 512
        row["art"] = {
            "redlines": [
                dict(
                    match=key,
                    view="front",
                    size=512,
                    radius=52,
                    start=point.tolist(),
                    end=(point + [8, 2]).tolist(),
                    protect=[[260, 160]],
                )
            ]
        }
        after = layout(row)
        np.testing.assert_allclose(
            np.array(after.pins[key + ".Tip"]) - tip, axes @ [8, 0, -2] * span / 512, atol=1e-5
        )
        np.testing.assert_allclose(after.pieces["Face.Head"].points, before.pieces["Face.Head"].points)
        row["art"]["redlines"][0].update(start=[0, 0], end=[1, 1])
        with self.assertRaises(ValueError):
            layout(row)


class Native(unittest.TestCase):
    def setUp(self):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        astra_modeler.register()
        self.addCleanup(astra_modeler.unregister)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name) / "comparison"

    def test_preview_and_apply(self):
        row = recipe(part="head", quality="draft")
        build(row)
        initial = stage._ids()
        original = C.scene
        session.create(
            C,
            row,
            self.out,
            part="hair",
            size=144,
            samples=1,
            views=["front", "right", "bare_r"],
            direction="plus",
        )
        self.assertEqual(C.scene, original)
        self.assertEqual(stage._ids(), initial)
        study = records.Study(self.out)
        self.assertEqual(session.source(C, "Lyra"), row)
        self.assertTrue(study.items["plus"]["passed"])
        self.assertEqual(len(study.checks["plus"]["visibility"]), 18)
        self.assertIn("low_l", study.checks["plus"]["contours"])
        self.assertIn("Hair.", (self.out / "next.md").read_text(encoding="utf-8"))
        C.scene.astra_studio.folder = str(self.out)
        self.assertEqual(bpy.ops.astra.studio(action="apply"), {"FINISHED"})
        self.assertEqual(session.source(C, "Lyra"), study.rows["plus"])
        with self.assertRaises(ValueError):
            ui.apply(C, study, "plus", "Lyra")
        (self.out / "base" / "front.png").write_bytes(b"broken")
        with self.assertRaises(ValueError):
            records.Study(self.out)

    def test_small_paint_stays_connected(self):
        full = read(ROOT / "examples/studio/lyra.json")["character"][0]
        row = {k: full[k] for k in ("name", "style", "face", "hair")}
        row.update(part="head", quality="draft")
        row["face"].update(
            eyes=0.82,
            openness=0.62,
            iris=0.84,
            pupil=0.77,
            glint=0.45,
            lash=1.29,
            gaze=[0.65, -0.75],
            brow=-0.92,
        )
        build(row)
        _, stored = session.read_character(C, row["name"])
        result = session.inspect(C, row, stored["pins"])
        self.assertEqual(result["checks"]["assembly"], "pass")
        # Narrowing the lid too far is still caught by the independent iris gate.
        self.assertEqual(result["checks"]["eye_R"], "fail")
        self.assertIn("eye_R", result["failures"])

    def test_blender_guards(self):
        row = recipe(part="face", quality="draft")
        build(row)
        head = bpy.data.objects["Lyra.Face.Head"]
        head.data.vertices[1].co[2] += 0.008
        with self.assertRaises(ValueError):
            session.source(C, "Lyra")
        ids = stage._ids()
        with self.assertRaises(ValueError):
            session.create(
                C, row, self.out, part="eyes", size=145, views=["hem"], direction="base", samples=1
            )
        self.assertFalse(self.out.exists())
        self.assertEqual(stage._ids(), ids)

    def test_camera(self):
        row = recipe(part="head", quality="draft")
        row.update(rotate=[10, 15, 40], art=dict(far_eye=0.9, chin=0.7, shade=0.35, softness=0.8))
        build(row)
        scene, info = stage.make(C, "Lyra", samples=1)
        self.assertGreater(info["correction"]["keys"], 2)
        head = scene.objects["Stage.Face.Head"]
        for shot, expected in [("left", [1, 0]), ("front", [0, 0]), ("right", [0, 1]), ("front", [0, 0])]:
            optics.aim(scene, scene.camera, row, shot, 256)
            C.view_layer.update()
            np.testing.assert_allclose(
                [k.value for k in head.data.shape_keys.key_blocks[1:]], expected, atol=1.0e-3
            )
        self.assertIsNone(bpy.data.objects["Lyra.Face.Head"].data.shape_keys)


if __name__ == "__main__":
    result = unittest.main(argv=[sys.argv[0]], verbosity=2, exit=False).result
    if not result.wasSuccessful():
        raise AssertionError("Studio test failure")
