# SPDX-License-Identifier: GPL-3.0-or-later
"""Integration and unit tests for native surface studies. Only use an isolated Blender process."""

import copy
import os
import sys
import tempfile
import unittest
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [os.getenv("ASTRA_TEST_ROOT", str(ROOT)), str(Path(__file__).resolve().parent)]
from known import make_map

from astra_modeler import library
from astra_modeler.character import templates
from astra_modeler.character.construct import layout, read_character
from astra_modeler.diagnostics import evaluate
from astra_modeler.images import png
from astra_modeler.motion import Changes, execute
from astra_modeler.projection import World
from astra_modeler.spec import Project, read
from astra_modeler.surface import (
    anchors,
    briefs,
    expressions,
    field,
    input,
    integrate,
    pleats,
    portrait,
    sections,
    stage,
    study,
)
from astra_modeler.surface.rig import _quantize
from astra_modeler.surface.skeleton import Skeleton
from astra_modeler.variants import choose, preview, signature

DEMO = Path(__file__).resolve().parents[2] / "examples/inputs/surface"


class Temp(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory(prefix="Astra 表面 ")
        self.addCleanup(self._temp.cleanup)
        self.folder = Path(self._temp.name)
        self.p = Project.load(DEMO / "project.json")
        self.drawing = Project.load(DEMO.parent / "character/project.json")
        self.guide = read(DEMO / "pleats.json")


class NormalMath(unittest.TestCase):
    def test_rgb_axes(self):
        a = np.array([[[127.5, 127.5, 255], [127.5, 255, 127.5]]])
        n, w, _ = integrate.decode(a, np.ones((1, 2), bool), "down")
        self.assertTrue(np.allclose(n, [[[0, 0, 1], [0, -1, 0]]]))
        self.assertTrue(np.allclose(w, [[1, 0]]))

    def test_bad_channels(self):
        for a in (np.ones((1, 1)), np.ones((1, 1, 2)), np.ones((1, 1, 4)), np.nan * np.ones((1, 1, 3))):
            self.assertRaises(ValueError, integrate.decode, a, np.ones((1, 1), bool))
        self.assertRaises(ValueError, integrate.sample, np.ones((1, 3)), np.array([1.0]), np.array([1.0]))

    def test_interpolation(self):
        a = np.array([[0.0, 1.0], [2.0, 3.0]])
        self.assertAlmostEqual(float(integrate.sample(a, np.array(1.0), np.array(1.0))), 1.5)
        self.assertAlmostEqual(float(integrate.sample(a, np.array(0.5), np.array(0.5))), 0.0)

    def test_plane(self):
        y, x = np.mgrid[:39, :51]
        d = 0.12 * x - 0.09 * y
        n = integrate.gradients(d, 1)
        self.assertTrue(np.allclose(n[0, 0] * np.linalg.norm([0.12, 0.09, 1]), [-0.12, -0.09, 1.0]))
        self.assertLess(integrate.curl_error(n, np.ones_like(d))["p90"], 1e-10)
        q, _ = integrate.reconstruct(n, np.ones_like(d), d, 1.0)
        self.assertLess(np.max(abs(q)), 1e-8)

    def test_inconsistent_and_occluded(self):
        y, x = np.mgrid[-1:1:91j, -1:1:91j]
        d = 0.05 * np.exp(-20 * (x * x + y * y))
        n = integrate.gradients(d, 2 / 90)
        w = np.ones_like(d)
        w[:, :11] = 0
        n[:, :11] = [1, 0, 0.025]
        n[35, 34] = [-1, 0, 0.15]
        q, steps = integrate.reconstruct(n, w, np.zeros_like(d), 2 / 90, radius=0.23)
        self.assertLess(np.linalg.norm(q - d), np.linalg.norm(d) * 0.61)
        self.assertLess(np.max(abs(q[:, 1])), 0.001)
        self.assertEqual(len(steps), 3)
        self.assertLess(steps[-1]["relative_residual"], 1.1e-6)

    def test_invalid_solve(self):
        d = np.ones((8, 8))
        n = integrate.gradients(d, 1.0)
        for w in (d * 0, d * 2, d * np.nan):
            self.assertRaises(ValueError, integrate.reconstruct, n, w, d, 1.0)
        self.assertRaises(ValueError, integrate.reconstruct, n, d, d, -1.0)

    def test_checksum_and_bounds(self):
        r = 5
        x, z, h = field.grid(r)
        delta = 0.021 * np.sin(z * 7) * np.cos(x * 4)
        data = field.encode(delta[:, 9 * r :], r, "unit")
        self.assertTrue(np.allclose(field.field(data)(x, z, 1), delta, atol=2.1e-6))
        self.assertTrue(np.allclose(field.field(data)(x, z, -1), 0))
        for change in [
            dict(data="!"),
            dict(sha256="x"),
            dict(amount=2),
            dict(resolution=7),
            dict(data="X" * 120000),
        ]:
            self.assertRaises(ValueError, field.field, dict(data, **change))
        self.assertRaises(ValueError, field.encode, delta * 6, r, "bad")

    def test_weights(self):
        rng = np.random.default_rng(123)
        w = rng.random((1900, 4))
        w /= w.sum(1, keepdims=True)
        q = _quantize(w)
        self.assertTrue(np.all(q.sum(1) == 2048))
        self.assertLess(np.max(abs(w - q / 2048)), 0.0014)


class Reference(Temp):
    def test_blueprint_family(self):
        for kind, part, ids in [
            ("turnaround", None, ["front", "side"]),
            ("without_accessory", "bag", ["front"]),
            ("base_layer", None, ["front"]),
            ("normal", "face", ["face"]),
            ("normal_sheet", "skirt", ["side"]),
        ]:
            q = briefs.plan(self.drawing, None, kind, part, ids)
            item = q["reference_requests"][0]
            self.assertEqual(item["kind"], kind)
            self.assertEqual(item["isolated"], bool(part and kind != "without_accessory"))
            self.assertIn("背景", item["suggested_prompt"])
            self.assertGreater(len(item["suggested_prompt"]), 80)

    def test_bad_brief(self):
        for kind, part, ids in [
            ("normal", None, None),
            ("without_accessory", None, ["front"]),
            ("normal", "face", ["aux-face"]),
            ("turnaround", "missing", None),
            ("normal_sheet", None, ["front", "front"]),
        ]:
            self.assertRaises(ValueError, briefs.plan, self.p, None, kind, part, ids)

    def test_repeat_after_relocation(self):
        for kind, part, ids in [("normal", "face", ["face"]), ("normal_sheet", "skirt", ["front", "side"])]:
            q = briefs.plan(self.p, None, kind, part, ids)
            self.assertFalse(q["reference_requests"])
            self.assertEqual(q["coverage"][part]["status"], "already_registered")

    def test_cannot_promote_normal_to_ground_truth(self):
        r = self.p.refs[3]
        self.assertFalse(self.p.measurable(dict(r, camera_confirmed=True, purpose="measurement")))
        self.assertRaises(
            ValueError,
            library.decide,
            self.p,
            self.folder / "bad",
            "aux-face",
            True,
            confirm_camera=True,
            metadata=dict(purpose="measurement"),
        )

    def test_pending_and_false_optin(self):
        for state in ("pending", "rejected"):
            self.p.refs[3]["status"] = state
            self.assertRaises(ValueError, input.load, self.p, self.guide["face"], True)
        self.p.refs[3]["status"] = "accepted"
        for allow in (1, False):
            self.assertRaises(
                ValueError, input.load, self.p, dict(self.guide["face"], allow_generated=allow), True
            )

    def test_refuse_sheet_without_panel(self):
        for k in ("aux-normal_sheet", "aux-turnaround", "aux-skirt"):
            self.assertRaises(ValueError, input.load, self.p, dict(id=k, allow_generated=True))

    def test_reject_wrong_scope(self):
        self.assertRaises(ValueError, portrait.fit, self.p, dict(self.guide["face"], id="aux-skirt"), {})
        self.assertRaises(
            ValueError,
            input.load,
            self.p,
            dict(id="aux-turnaround", allow_generated=True, crop=[0, 0, 300, 600]),
            True,
        )

    def test_anchor_policy(self):
        z = np.array([5.0, 5.1, 5.2])
        self.assertRaises(
            ValueError, anchors._draw, self.p, self.guide["sections"][0]["side"], "side", "skirt", z
        )
        self.assertRaises(ValueError, anchors._settings, dict(heights=[1, 1, 1], side={}, front={}))

    def test_known_data_and_green_sign(self):
        p, cfg = make_map(self.folder, dict(nose=0.67))
        self.assertRaisesRegex(ValueError, "green", portrait.fit, p, dict(cfg, green="down"), {})
        encoded, report = portrait.fit(p, cfg, {}, self.folder)
        self.assertLess(report["after"]["mean"], report["before"]["mean"])
        self.assertEqual(encoded, portrait.fit(p, cfg, dict(normal_fit=encoded))[0])

    def test_flat_map(self):
        p, cfg = make_map(self.folder, dict(nose=0.71))
        png(self.folder / "flat.png", np.full((441, 361, 3), [128, 128, 255], np.uint8))
        p.refs[0]["image"] = "flat.png"
        self.assertRaisesRegex(ValueError, "red", portrait.fit, p, cfg, {})

    def test_registration(self):
        mask = np.ones((55, 44), bool)
        u = np.zeros((3, 3))
        for cfg in (
            dict(rows=[[1, 2], [0, 8]]),
            dict(rows=[[0, 1], [1, 2]]),
            dict(widths=[[0, 44], [1, np.nan]]),
        ):
            self.assertRaises(ValueError, portrait._align, u, u, mask, cfg)

    def test_real_face_confidence(self):
        code, info = portrait.fit(self.p, self.guide["face"], {}, self.folder)
        self.assertGreater(info["before"]["count"], 12000)
        self.assertLess(info["after"]["mean"], info["before"]["mean"])
        self.assertLess(info["anchors"]["after_rms"], info["anchors"]["before_rms"])
        self.assertGreater(info["length_outliers"], 0.02)
        self.assertEqual(code["source"], self.p.refs[3]["sha256"])
        self.assertLess(info["max_displacement"], 0.08)


class Profiles(Temp):
    def panels(self):
        p = Project(root=self.folder)
        for i, (k, start, end) in enumerate([("front", 16, 72), ("side", 12, 60), ("back", 24, 80)]):
            px = np.full((64, 96, 3), 255, np.uint8)
            px[1:63, start:end] = [9, 30 + i, 85]
            png(self.folder / (k + ".png"), px)
            p.refs.append(
                dict(id=k, image=k + ".png", view="right" if k == "side" else k, center=[0, 0, 2], scale=16)
            )
        return p, dict(
            id="coat",
            front=dict(id="front"),
            side=dict(id="side"),
            back=dict(id="back"),
            span=[0.25, 3.75],
            count=9,
        )

    def test_raw_physical_axes(self):
        p, cfg = self.panels()
        report, path = sections.measure(p, cfg, self.folder)
        self.assertFalse(report["blocked"])
        self.assertTrue(np.allclose(path[:, [0, 1, 3, 4]], [-0.25, -0.75, 1.75, 1.5]))
        self.assertEqual(report["median_rear_error"], 0.0)
        self.assertTrue(np.all(np.diff(path[:, 2]) > 0))

    def test_small_hole(self):
        p, cfg = self.panels()
        cfg["side"]["skip"] = [[24, 26]]
        report, path = sections.measure(p, cfg)
        self.assertEqual(report["rejected"], 2)
        self.assertIsNotNone(path)
        cfg["side"]["skip"] = [[24, 43]]
        report, path = sections.measure(p, cfg)
        self.assertTrue(report["blocked"])
        self.assertIsNone(path)

    def test_clip_and_multiple_components(self):
        a = np.zeros(24, bool)
        a[2:9] = a[11:15] = True
        self.assertEqual(sections._run(a, 4, 1), (2, 9))
        self.assertEqual(sections._run(a, 4, 2), (2, 15))
        self.assertIsNone(sections._run(a, 9, 1))
        a[:2] = True
        self.assertIsNone(sections._run(a, 3, 1))

    def test_wrong_rotation(self):
        p, cfg = self.panels()
        p.refs[1]["view"] = "front"
        self.assertRaisesRegex(ValueError, "orthographic", sections.measure, p, cfg)

    def test_bad_profiles(self):
        p, cfg = self.panels()
        for change in (
            dict(span=[1, 1]),
            dict(count=1),
            dict(unknown=True),
            dict(front=dict(id="front", crop=[0, 0, 20, 10])),
        ):
            self.assertRaises(ValueError, sections.measure, p, dict(cfg, **change))

    def test_duplicate_panels(self):
        cfg = self.guide["sections"][0]
        cfg["side"] = cfg["front"]
        self.assertRaisesRegex(ValueError, "different panel", sections.measure, self.p, cfg)

    def test_generated_sheet_occlusion(self):
        for key in ("scan-turnaround", "scan-normal_sheet"):
            item = read(DEMO / (key + ".json"))["sections"][0]
            report, path = sections.measure(self.p, item)
            self.assertTrue(report["blocked"])
            self.assertGreater(report["jump_rows"], 0)
            self.assertIsNone(path)

    def test_recovery_request(self):
        self.p.data["requests"].pop()
        self.p.refs.pop()
        cfg = read(DEMO / "scan-normal_sheet.json")
        out = self.folder / "blocked"
        result = study.run(bpy.context, self.p, cfg, out, existing=False)
        self.assertTrue(result["blocked"])
        self.assertFalse(result["proposed"])
        self.assertFalse((out / "recipe.json").exists())
        item = read(result["queue"])["reference_requests"][0]
        self.assertTrue(item["isolated"])
        self.assertEqual(item["part"], "skirt")
        self.assertEqual([r["id"] for r in item["sources"]], ["front", "side"])

    def test_good_skirt(self):
        item = self.guide["sections"][0]
        r, path = sections.measure(self.p, item, self.folder)
        self.assertEqual((r["measured"], r["total"]), (310, 310))
        c = r["creases"]
        self.assertEqual(c["measured"], 12)
        self.assertEqual(c["mirrored"], 2)
        self.assertTrue(np.all(np.diff(path[:, 2]) > 0))
        for k in ["front", "side"]:
            self.assertLess(r["anchors"][k]["after_rms"], r["anchors"][k]["before_rms"])

    def test_periodic_pleats(self):
        a = np.arange(14) * 360 / 14
        f = pleats.wave_function(dict(angles=a.tolist()), 14)
        angle = np.linspace(-0.3, 6.5, 101)
        self.assertTrue(np.allclose(f(angle + 2 * np.pi), f(angle)))
        self.assertRaises(ValueError, pleats.wave_function, dict(angles=a[::-1].tolist()), 14)

    def test_new_output_only(self):
        path = self.folder / "report.json"
        path.write_text("original")
        self.assertRaises(FileExistsError, study.run, bpy.context, self.p, self.guide, self.folder)
        self.assertEqual(path.read_text(), "original")


class Blender(Temp):
    def setUp(self):
        super().setUp()
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.c = bpy.context

    def create(self, part="face"):
        row = templates.recipe("星", part, quality="draft")
        with Changes(self.c) as txn:
            execute(self.c, txn, Project(), dict(character=[row]), self.folder)
            txn.commit()
        return row

    def test_independent_loft_no_commit(self):
        out = self.folder / "loft"
        r = study.run(self.c, self.p, read(DEMO / "loft.json"), out, existing=False)
        self.assertTrue(r["proposed"])
        self.assertEqual(len(self.c.scene.objects), 0)
        with Changes(self.c) as txn:
            execute(self.c, txn, Project(), read(r["recipe"]), out)
            self.assertIn("Bell", self.c.scene.objects)
        self.assertEqual(len(self.c.scene.objects), 0)

    def test_preview_and_apply(self):
        self.create()
        out = self.folder / "study"
        cfg = dict(read(DEMO / "face.json"), name="星")
        old = signature(World(self.c))
        r = study.run(self.c, self.p, cfg, out)
        self.assertEqual(old, signature(World(self.c)))
        p = Project.load(out / "project.json")
        preview(self.c, p, read(r["variants"]), out, self.folder / "compare")
        self.assertEqual(old, signature(World(self.c)))
        with Changes(self.c) as txn:
            choose(self.c, self.folder / "compare", "surface", txn)
            self.assertNotEqual(old, signature(World(self.c)))
            self.assertTrue(all(v["status"] == "pass" for v in evaluate(World(self.c, p)).values()))
            txn.commit()
        row = read_character(self.c, "星")[1]["recipe"]
        self.assertEqual(row, read(r["rebuild"])["character"][0])
        second = study.run(self.c, self.p, cfg, self.folder / "repeat")
        self.assertFalse(second["proposed"])
        self.assertTrue(read(second["report"])["already_applied"])

    def test_reject_user_edit(self):
        self.create()
        self.c.scene.objects["星.Face.Head"].data.vertices[1].co.x += 0.02
        self.assertRaisesRegex(ValueError, "user edit", stage.make, self.c, "星")
        self.assertRaisesRegex(
            ValueError,
            "user edit",
            study.run,
            self.c,
            self.p,
            dict(read(DEMO / "face.json"), name="星"),
            self.folder / "failure",
        )
        self.assertFalse((self.folder / "failure").exists())

    def test_stage_rollback(self):
        self.create()

        def counts():
            return [len(getattr(bpy.data, n)) for n in stage.DATA]

        start = counts()
        original = self.c.scene.name
        self.assertRaises(ValueError, stage.make, self.c, "星", rig=True)
        self.assertEqual(counts(), start)
        self.assertEqual(self.c.scene.name, original)

    def test_studio_style(self):
        self.create()
        scene, info = stage.make(self.c, "星", style="studio")
        self.assertNotIn("cel", info)
        self.assertEqual(len([o for o in scene.objects if o.type == "LIGHT"]), 3)
        self.assertEqual(len(info["cameras"]), 6)
        self.assertRaises(ValueError, stage.render, scene, info, ["bad"], self.folder, 128)

    def test_cel_relight_and_render(self):
        self.create()
        scene, info = stage.make(self.c, "星", samples=1, height=108, stroke=0.0)
        self.assertEqual(info["cel"]["outlines"], 0)
        self.assertEqual(len(bpy.data.scenes), 2)
        stage.render(scene, info, ["front"], self.folder, 108)
        self.assertGreater((self.folder / "front.png").stat().st_size, 300)
        self.assertEqual(scene.camera["shot"], "turn")

    def test_full_character_animated(self):
        self.create("figure")
        original = self.c.scene
        scene, info = stage.make(self.c, "星", rig=True, motion=True, height=180, samples=1)
        arm = bpy.data.objects[info["rig"]["object"]]
        self.assertGreater(info["rig"]["bones"], 110)
        self.assertGreater(info["cel"]["outlines"], 80)
        self.assertEqual(len(arm.data.bones), info["rig"]["bones"])
        self.assertEqual(len(info["rig"]["expressions"]), len(expressions.EXPRESSIONS))
        self.assertEqual(scene.frame_current, 43)
        scene.frame_set(60)
        self.assertGreater(arm["Blink"], 0.995)
        self.assertEqual(len(scene.objects["Stage.Face.Head"].modifiers), 2)
        self.assertEqual(len(original.objects["星.Face.Head"].modifiers), 0)
        self.assertGreater(len(scene.objects["Stage.Face.Head"].data.shape_keys.key_blocks), 1)

    def test_repeat_profile(self):
        row = templates.recipe("Sample", "figure", quality="draft")
        item = self.guide["sections"][0]
        item.pop("creases")
        report, path = sections.measure(self.p, item)
        commands = [(report, item["fit"], path)]
        study._adjust(row, commands)
        first = copy.deepcopy(row)
        study._adjust(row, commands)
        self.assertEqual(row, first)
        self.assertEqual(len(row["profiles"]), 2)

    def test_skeleton_fingers_no_cross_digit(self):
        row = templates.recipe("Sample", "figure", quality="draft")
        row["hands"].update(pose="cup")
        plan = Skeleton(layout(row), row)
        for side in ("L", "R"):
            names, weights = plan.assigned["Hand." + side + ".Skin"]
            self.assertEqual(len(names), 16)
            self.assertLessEqual(np.max(np.count_nonzero(weights > 0.04, axis=1)), 4)
            self.assertTrue(np.allclose(weights.sum(1), 1))
            self.assertEqual(plan.assigned["Hand." + side + ".Nail.Middle"][0], ["Middle.03." + side])


if __name__ == "__main__":
    print("BLENDER", bpy.app.version_string, "ASTRA", study.__file__, flush=True)
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    )
    if not result.wasSuccessful():
        raise AssertionError("Astra surface test failures")
