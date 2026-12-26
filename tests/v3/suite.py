# SPDX-License-Identifier: GPL-3.0-or-later
"""Regression tests on isolated empty scenes. Run only in a fresh Blender process."""

import copy
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, os.getenv("ASTRA_TEST_ROOT", str(ROOT)))
from astra_modeler import requests
from astra_modeler.character import advice, audit, drawing, templates, trace
from astra_modeler.character.assembly import assembly, islands
from astra_modeler.character.construct import KEY, layout, read_character
from astra_modeler.character.deform import handles
from astra_modeler.character.fingertips import fit, propose, run
from astra_modeler.character.hands import NAMES, POSES
from astra_modeler.character.pose import views
from astra_modeler.character.profiles import profile
from astra_modeler.diagnostics import evaluate
from astra_modeler.images import png
from astra_modeler.motion import Changes, execute
from astra_modeler.observe import dump
from astra_modeler.projection import Camera, World, basis
from astra_modeler.scene import array, local_vertices, transform
from astra_modeler.spec import Project, read
from astra_modeler.variants import choose, edit_report, preview, signature


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return bpy.context


def cube(name, location, size=1):
    bpy.ops.mesh.primitive_cube_add(size=size, location=location)
    result = bpy.context.object
    result.name = name
    return result


def points(ob):
    return transform(local_vertices(ob.data), np.array(ob.matrix_world))


def run_edit(txn, **data):
    return execute(bpy.context, txn, Project(), data, Path.cwd())


def make(row):
    with Changes(bpy.context) as txn:
        out = run_edit(txn, character=[row])
        txn.commit()
    return out["character"][0]


def count():
    data = bpy.data
    return tuple(len(x) for x in (data.collections, data.objects, data.meshes, data.materials))


def starter(part="hand", **params):
    return dict(name="Guide", part=part, quality="draft", **params)


def change(**params):
    return dict(name="Guide", update=True, **params)


def save_signature():
    return signature(World(bpy.context))


class TestCase(unittest.TestCase):
    def setUp(self):
        self.c = fresh()
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)

    def fails(self, error, **recipe):
        before = count()
        with self.assertRaisesRegex(ValueError, error), Changes(self.c) as txn:
            run_edit(txn, **recipe)
            txn.commit()
        self.assertEqual(before, count())


class Advice(TestCase):
    def test_focus_labels_reject_foreign_pins(self):
        self.assertIn("右の眉", advice.focus_text("face", ["Face.R.Eye.Brow"]))
        self.assertIn("left iris", advice.focus_text("face", ["Face.L.Eye.Iris"], True))
        self.assertIn("thumb", advice.focus_text("hand_l", ["Hand.L.Thumb.Tip"], True))
        for value in (["Hand.R.Thumb.Tip"], ["Hand.L.Wrist"] * 2, [], ["<script>"], [None], "hand_l"):
            with self.assertRaises(ValueError):
                advice.focus_text("hand_l", value)

    def test_scope_and_selected_sources(self):
        p, row, pins, cams = self.prepare("hands")
        p.refs.append(dict(p.refs[0], id="second"))
        p.refs.append(dict(p.refs[0], id="left", scope=["hand_l"]))
        cams["left"] = cams["front"]
        stats, items = self.suggest(p, row, pins, cams)
        self.assertEqual(len(items), 2)
        for q in items:
            expected = ["front", "left"] if q["part"] == "hand_l" else ["front"]
            self.assertEqual([s["id"] for s in q["sources"]], expected)
            self.assertEqual(q["focus_points"], stats[q["part"]]["visible"])
        p.data["coverage"] = {"parts": ["hand_r"]}
        stats, items = self.suggest(p, row, pins, cams, "filtered")
        self.assertEqual(stats["hand_l"]["status"], "disabled")
        self.assertEqual(len(items), 1)
        p.refs[0]["scope"] = ["hand_l"]
        stats, items = self.suggest(p, row, pins, cams, "out-of-scope")
        self.assertFalse(items)
        self.assertEqual(stats["hand_r"]["status"], "outside_scope")

    def prepare(self, part="hand", side="L"):
        row = starter(part, **(dict(hand={"side": side}) if part == "hand" else {}))
        setup = templates.project(row)
        img = self.folder / "original.png"
        png(img, np.full((256, 256, 3), 220, np.uint8))
        setup["references"] = [dict(id="front", view="front", image=img.name, scale=115, center=[0, 0, 0])]
        p = Project(setup, self.folder)
        receipt = make(row)
        cams = {"front": Camera("front", [0, 0, 0], 115, 256, 256, 20)}
        return p, row, trace.visible(receipt["recipe"], receipt["pins"]), cams

    def suggest(self, p, row, pins, cams, folder="advice", include=None, conflict=False):
        guide = dict(
            marks={
                "front": {
                    k: cams["front"].project(x).tolist()
                    for k, x in pins.items()
                    if include is None or k in include
                }
            }
        )
        errors = drawing.errors(guide, cams, pins, pins)
        if conflict:
            errors["conflicts"] = [dict(pin=next(iter(guide["marks"]["front"])))]
        out = self.folder / folder
        out.mkdir()
        stats = advice.plan(World(self.c, p), cams, row, pins, errors, out)
        return stats, read(out / "requests.json")["reference_requests"]

    def test_per_hand_framing_and_aggregate_retained(self):
        p, row, pins, cams = self.prepare("hands")
        names = World(self.c, p)
        self.assertEqual(set(names.resolve("@hands")), set(names.resolve(["@hand_l", "@hand_r"])))
        self.assertFalse(p.parts["hands"]["coverage"])
        self.assertEqual(
            set(q["part"] for q in requests.analyze(p)["reference_requests"]), {"hand_l", "hand_r"}
        )
        original = save_signature()
        stats, items = self.suggest(p, row, pins, cams)
        self.assertEqual(set(stats), {"hand_l", "hand_r"})
        self.assertEqual({q["part"] for q in items}, {"hand_l", "hand_r"})
        for q in items:
            group = q["part"]
            self.assertIn("左手" if group == "hand_l" else "右手", q["suggested_prompt"])
            self.assertEqual(q["kind"], "isolated")
            self.assertTrue(q["isolated"])
            self.assertEqual(q["depth_from"], "front")
            self.assertGreaterEqual(stats[group]["angle_degrees"], 30)
            self.assertTrue(stats[group]["visible"])
            self.assertTrue((self.folder / "advice" / q["guide"]).is_file())
        self.assertEqual(original, save_signature())

    def test_use_existing_view_and_check_crop(self):
        p, row, pins, cams = self.prepare("hand")
        first = "Hand.L.Index.Tip"
        a, b = self.suggest(p, row, pins, cams)
        self.assertTrue(b)
        usable = a["hand_l"]["visible"]
        view = b[0]["view"]
        p.refs.append(dict(p.refs[0], id="other", view=view))
        cams["other"] = Camera(view, [0, 0, 0], 115, 256, 256, 20)
        stats, items = self.suggest(p, row, pins, cams, "confirm", include=usable)
        self.assertFalse(items)
        self.assertEqual(stats["hand_l"]["status"], "review_existing")
        self.assertEqual(stats["hand_l"]["review"]["other"], usable)
        cams["other"] = Camera(view, [2, 2, 50], 115, 256, 256, 20)
        stats, items = self.suggest(p, row, pins, cams, "outside", include=usable)
        self.assertEqual(len(items), 1)
        self.assertFalse(stats["hand_l"]["review"])
        self.assertIn(first, pins)

    def test_conflicts_and_invalid_parts_do_not_request(self):
        p, row, pins, cams = self.prepare()
        stats, items = self.suggest(p, row, pins, cams, conflict=True)
        self.assertFalse(items)
        self.assertEqual(stats["hand_l"]["status"], "check_correspondence")
        p.parts["hand_l"]["objects"] = "=*"
        p.parts["hand_l"]["optional"] = True
        stats, items = self.suggest(p, row, pins, cams, "bad")
        self.assertFalse(items)
        self.assertEqual(stats["hand_l"]["status"], "check_part")
        p.parts["hand_l"]["optional"] = False
        stats, items = self.suggest(p, row, pins, cams, "other-assembly")
        self.assertFalse(items)
        self.assertEqual(stats["hand_l"]["status"], "check_part")
        del p.parts["hand_l"]
        stats, items = self.suggest(p, row, pins, cams, "missing")
        self.assertFalse(items)
        self.assertEqual(stats["hand_l"]["status"], "missing_part")

    def test_no_parallel_request_and_policies(self):
        p, row, pins, cams = self.prepare(side="R")
        self.assertNotIn("hand_l", p.parts)
        rule = p.parts["hand_r"]
        rule["views"] = ["front", "back", {"yaw": 22}, {"yaw": 180, "pitch": 21}]
        stats, items = self.suggest(p, row, pins, cams)
        self.assertFalse(items)
        self.assertEqual(stats["hand_r"]["status"], "no_complementary_view")
        rule["views"] = advice.directions(row, "hand_r")
        for i, (opts, reason) in enumerate(
            [({"allow_isolation": False}, "manual_or_disabled"), ({"limit": 0}, "outside_limit")]
        ):
            p.data["coverage"] = opts
            stats, items = self.suggest(p, row, pins, cams, "opts" + str(i))
            self.assertFalse(items)
            self.assertEqual(stats["hand_r"]["status"], reason)

    def test_facial_angles_are_relative_to_head(self):
        from astra_modeler.character.geometry import rotation

        for rotate, head in (
            ([0, 0, 0], [0, 0, 0]),
            ([35, 59, 132], [15, -7, 22]),
            ([-83, 5, 15], [0, 0, -7]),
        ):
            row = starter("figure", rotate=rotate, outfit=dict(head_turn=head))
            p = templates.project(row)
            axis = rotation(rotate) @ rotation(head) @ basis("front")[2]
            for view in p["parts"]["face"]["views"]:
                self.assertGreater(axis @ basis(view)[2], 0.28)
                self.assertNotIn("roll", view)
            self.assertFalse(p["parts"]["eyes"]["coverage"])
            self.assertFalse(p["parts"]["earrings"]["coverage"])

    def test_facial_prompt_pack_and_pending_reply(self):
        import zipfile

        from astra_modeler import library

        p, row, pins, cams = self.prepare("face")
        p.parts["face"]["views"] = ["back", *advice.directions(row, "face")]
        stats, items = self.suggest(p, row, pins, cams)
        self.assertEqual(len(items), 1)
        q = items[0]
        self.assertGreater(basis(q["view"])[2] @ basis("front")[2], 0)
        self.assertEqual(stats["face"]["request"], q["id"])
        self.assertIn(advice.focus_text("face", q["focus_points"]), q["suggested_prompt"])
        source = self.folder / "advice/requests.json"
        pack = library.pack(p, self.folder / "pack", source, q["id"])
        with zipfile.ZipFile(pack["archive"]) as z:
            self.assertIn("camera.png", z.namelist())
            self.assertIn("目元", z.read("prompt.txt").decode())
        dummy = self.folder / "dummy.png"
        png(dummy, np.full((128, 128, 3), 133, np.uint8))
        dest = self.folder / "pending"
        library.register(p, dest, dummy, request=q["id"], queue=source)
        pending = Project.load(dest / "project.json")
        stats, items = self.suggest(pending, row, pins, cams, "blocked")
        self.assertFalse(items)
        self.assertEqual(stats["face"]["status"], "pending_review")
        self.assertEqual(pending.refs[-1]["status"], "pending")
        reject = self.folder / "decline"
        library.decide(pending, reject, pending.refs[-1]["id"], False, notes="目の色を原画に合わせる")
        project = Project.load(reject / "project.json")
        retry = self.folder / "retry"
        retry.mkdir()
        task = requests.retry(project, pending.refs[-1]["id"], out=retry)["reference_requests"][0]
        self.assertEqual(q["focus_points"], task["focus_points"])
        self.assertIn("目の色", task["suggested_prompt"])
        library.pack(project, self.folder / "retry-pack", retry / "requests.json", task["id"])
        bad_queue = read(source)
        bad_queue["reference_requests"][0]["focus_points"] = ["Face.Unknown"]
        dump(self.folder / "modified.json", bad_queue)
        with self.assertRaisesRegex(ValueError, "landmark"):
            library.pack(p, self.folder / "changed-pack", self.folder / "modified.json", q["id"])

    def test_trace_reports_and_rollback(self):
        p, row, pins, cams = self.prepare("hand")
        sig = save_signature()
        args = SimpleNamespace(name="Guide", ids=None, guide=None, suggest_views=True)
        with self.assertRaisesRegex(ValueError, "--guide"):
            trace.run(self.c, args, p, self.folder / "invalid")
        self.assertFalse((self.folder / "invalid").exists())
        args.guide = self.folder / "marks.json"
        guide = dict(marks={"front": {k: cams["front"].project(x).tolist() for k, x in pins.items()}})
        dump(args.guide, guide)
        target = self.folder / "fixed"
        report = trace.run(self.c, args, p, target)
        self.assertFalse(report["proposed"])
        self.assertTrue(Path(report["queue"]).is_file())
        self.assertEqual(report["advice"]["hand_l"]["status"], "suggested")
        self.assertIn('"asks":{"hand_l":', (target / "board.html").read_text(encoding="utf8"))
        guide["marks"]["front"]["Hand.L.Index.Tip"][0] += 5
        dump(args.guide, guide)
        p.parts["hand_l"]["views"] = []
        with self.assertRaisesRegex(ValueError, "directions"):
            trace.run(self.c, args, p, self.folder / "failed")
        self.assertFalse((self.folder / "failed").exists())
        self.assertEqual(save_signature(), sig)


class Geometry(TestCase):
    def test_profile_control_rows_and_edges(self):
        field = profile(
            dict(
                rows=[[0, 1, 1, 0, 0, 0], [1, 2, 0.5, 0.2, 0.3, 1.5], [2, 1.4, 1.2, 0, 0, 1.8]],
                pivot=[0.2, 0.6],
            )
        )
        np.testing.assert_allclose(field([[1, 1, 1]])[0], [2.0, 1.1, 1.5], atol=1.0e-8)
        q = field(np.column_stack((np.ones((1000, 2)), np.linspace(-1, 3, 1000))))
        self.assertTrue(np.all(np.diff(q[:, 2]) > 0))
        np.testing.assert_allclose(q[[0, -1], 2], [-1, 2.8])

    def test_profile_bilateral_plane(self):
        field = profile(
            dict(rows=[[0, 1.5, 1, 0.2, 0, 0], [1, 1.5, 1, 0.2, 0, 1]], pivot=[1, 0], bilateral=True)
        )
        np.testing.assert_allclose(field([[2, 2, 0]])[0], [2.7, 2, 0])
        np.testing.assert_allclose(field([[-2, 2, 0]])[0], [-2.7, 2, 0])
        with self.assertRaisesRegex(ValueError, "one side"):
            field([[2, 0, 1], [-2, 0, 1]])
        with self.assertRaisesRegex(ValueError, "cross"):
            field([[0.05, 0, 0.5]])

    def test_profile_bad_shapes(self):
        for rows in (
            [[0, 1, 1, 0, 0, 0]],
            [[0, 2, 1, 0, 0, 0], [0, 2, 1, 0, 0, 2]],
            [[0, 2, 1, 0, 0, 0], [1, 2, 1, 0, 0, 0]],
            [[0, -1, 2, 2, 3, 4], [2, 1, 1, 2, 3, 5]],
        ):
            with self.assertRaises(ValueError):
                profile(dict(rows=rows))
        self.fails(
            "No generated",
            character=[
                starter(profiles=[dict(match="NotFound", rows=[[0, 1, 1, 0, 0, 0], [1, 1, 1, 0, 0, 1]])])
            ],
        )

    def test_profile_step_world_coordinates(self):
        a = cube("a", [1, 2, 0.5])
        before = points(a)
        with Changes(self.c) as txn:
            out = run_edit(
                txn,
                steps=[dict(targets="a", profile=dict(rows=[[0, 1, 1, 0, 0, 0], [1, 2, 1, 0, 0.1, 1.2]]))],
            )
            self.assertEqual(out["steps"][0]["total"], 4)
            np.testing.assert_allclose(points(a)[:, 0], before[:, 0] * (1 + before[:, 2]))
        np.testing.assert_array_equal(points(a), before)

    def test_sculpt_exact_mirror_fixed_and_cutoff(self):
        fn = handles(
            dict(
                radius=[1, 2, 0.5],
                pins=[dict(at=[1, 0, 0], move=[0.08, 0.05, 0.02]), dict(at=[1, 0.2, 0], fixed=True)],
                mirror="x",
            )
        )
        src = np.array([[1, 0, 0], [-1, 0, 0], [1, 0.2, 0], [-1, 0.2, 0], [1, 0, 0.5001], [2, 0, 0]])
        out = fn(src)
        np.testing.assert_allclose(out[:2], [[1.08, 0.05, 0.02], [-1.08, 0.05, 0.02]], atol=1.0e-8)
        np.testing.assert_allclose(out[2:], src[2:], atol=1.0e-8)
        np.testing.assert_allclose(
            fn(np.repeat(src, 1000, axis=0)), np.repeat(out, 1000, axis=0), atol=1.0e-9
        )

    def test_sculpt_rejects_ambiguous_pins(self):
        p = dict(at=[0, 0, 0], move=[1, 0, 0])
        for args in (
            dict(pins=[p], radius=0),
            dict(pins=[p], radius=3, mirror="x"),
            dict(pins=[p, p], radius=2),
            dict(pins=[p], radius=1, limit=0.1),
            dict(pins=[dict(p, fixed=True)], radius=1),
            dict(pins=[p], radius=1, plane=0),
        ):
            with self.assertRaises(ValueError):
                handles(args)

    def test_sculpt_follower_preserves_rollback(self):
        a = cube("driver", [0, 0, 0])
        b = cube("trim", [0, 0, 0])
        prev = points(a)
        move = dict(radius=0.4, pins=[dict(at=[0.5, 0.5, 0.5], to=[0.59, 0.5, 0.49])])
        with Changes(self.c) as txn:
            out = run_edit(
                txn,
                steps=[dict(targets="driver", sculpt=move, followers=[dict(targets="trim", mode="field")])],
            )
            self.assertEqual(out["steps"][0]["total"], 2)
            np.testing.assert_allclose(points(a), points(b))
            self.assertGreater(points(a)[:, 0].max(), 0.58)
        for ob in (a, b):
            np.testing.assert_array_equal(points(ob), prev)

    def test_sculpt_inversion_and_overstretch(self):
        a = cube("body", [0, 0, 0])
        original = points(a)
        for dx, limit in ((1.0, 1.25), (-1.5, 100)):
            self.fails(
                "stretch|turn",
                steps=[
                    dict(
                        targets="body",
                        sculpt=dict(
                            radius=0.34,
                            stretch=limit,
                            limit=2,
                            pins=[dict(at=[0.5, 0.5, 0.5], move=[dx, 0, 0])],
                        ),
                    )
                ],
            )
            np.testing.assert_array_equal(points(a), original)

    def test_empty_target_fails_closed(self):
        cube("NeverAll", [0, 0, 0])
        for transform_data in [dict(sculpt={}), dict(profile={}), dict(reflect={}), dict(seat={})]:
            self.fails("targets", steps=[dict(targets=None, **transform_data)])

    def test_reflect_oblique_normals_and_winding(self):
        ob = cube("plate", [1, 1, 0.5])
        ob.rotation_euler = (0.14, 0.29, -0.18)
        ob.scale = (1.7, 0.65, 0.83)
        self.c.view_layer.update()
        old = ob.data
        old.normals_split_custom_set([[0.2, 0.5, 0.84]] * len(old.loops))
        old.update()

        def normals(data):
            mat = np.array(ob.matrix_world)[:3, :3]
            a = array(data.corner_normals, "vector", 3) @ np.linalg.inv(mat)
            return a / np.linalg.norm(a, axis=1)[:, None]

        n = normals(old)
        src = points(ob)
        direct = np.array([1.0, 2.0, 0.0]) / np.sqrt(5)
        with Changes(self.c) as txn:
            run_edit(txn, steps=[dict(targets="plate", reflect=dict(normal=[1, 2, 0], plane=0.1))])
            self.assertNotEqual(old, ob.data)
            self.assertTrue(ob.data.has_custom_normals)
            np.testing.assert_allclose(
                points(ob), src + 2 * (0.1 - src @ direct)[:, None] * direct, atol=1.0e-6
            )
            expected = n - 2 * (n @ direct)[:, None] * direct
            for a, b in zip(old.polygons, ob.data.polygons):
                source = dict(zip(a.vertices, a.loop_indices))
                ids = [source[j] for j in b.vertices]
                np.testing.assert_allclose(
                    normals(ob.data)[list(b.loop_indices)], expected[ids], atol=0.0005
                )
            v = World(self.c, paint=False).surface("plate")
            a, b, c = v.points[v.tris].transpose(1, 0, 2)
            self.assertGreater(np.einsum("ij,ij->", np.cross(a, b), c), 0)
        self.assertEqual(old, ob.data)
        np.testing.assert_array_equal(points(ob), src)

    def test_reflect_does_not_change_shared_mesh(self):
        a = cube("a", [2, 0, 0])
        b = a.copy()
        b.name = "b"
        self.c.scene.collection.objects.link(b)
        self.c.view_layer.update()
        first = points(a)
        with Changes(self.c) as txn:
            run_edit(txn, steps=[dict(targets="a", reflect=dict(axis="x"))])
            np.testing.assert_allclose(points(a), first * [-1, 1, 1])
            np.testing.assert_allclose(points(b), first)
        self.assertEqual(a.data, b.data)

    def test_seat_bounded_and_idempotent(self):
        a = cube("stud", [0.64, 0, 0], 0.2)
        cube("support", [0, 0, 0])
        original = points(a)
        cfg = dict(targets="stud", seat=dict(supports="support", max_distance=0.052, embed=0.006))
        self.fails("beyond", steps=[dict(cfg, seat=dict(cfg["seat"], max_distance=0.039))])
        with Changes(self.c) as txn:
            runs = run_edit(txn, steps=[cfg, cfg])["steps"]
            self.assertEqual([x["total"] for x in runs], [8, 0])
            self.assertTrue(runs[-1]["objects"][0]["seat"]["already_touching"])
            np.testing.assert_allclose(points(a), original - [0.046, 0, 0], atol=1.0e-6)
        np.testing.assert_array_equal(points(a), original)
        self.fails("support itself", steps=[dict(cfg, seat=dict(cfg["seat"], supports="stud"))])


class Audit(TestCase):
    def world(self):
        self.c.view_layer.update()
        return World(self.c, paint=False)

    def test_plane_crossing_and_missing_detail(self):
        plate = cube("left", [0.04, 0, 0], 0.1)
        cube("right", [-1, 0, 0], 0.1)
        data = dict(target=["left", "right"], count=1)
        result = audit.pairs(self.world(), data)
        self.assertEqual(result["status"], "uncertain")
        self.assertEqual(result["on_plane"], ["left"])
        plate.location.x = 0.96
        result = audit.pairs(self.world(), dict(data, tolerance=0.01))
        self.assertEqual(result["status"], "fail")
        self.assertAlmostEqual(result["maximum"], 0.04, places=6)
        self.assertEqual(audit.pairs(self.world(), dict(data, tolerance=0.05))["status"], "pass")
        self.assertEqual(audit.pairs(self.world(), dict(data, target="missing.*"))["status"], "fail")

    def test_bijection_for_non_greedy_assignment(self):
        # The closest choice for row 0 could steal row 1's only legal match.
        matches = audit._threshold_assignment(np.array([[0.1, 0.16], [0.12, 0.52]]))
        self.assertEqual(matches, {0: 1, 1: 0})

    def test_oblique_normal(self):
        cube("one", [0, 2, 0], 0.4)
        cube("two", [-2, 0, 0], 0.4)
        data = dict(target="*", count=1, normal=[1, 1, 0], tolerance=0.00001)
        self.assertEqual(audit.pairs(self.world(), data)["status"], "pass")
        with self.assertRaisesRegex(ValueError, "nonzero"):
            audit.pairs(self.world(), dict(data, normal=[0, 0, 0]))
        with self.assertRaises(ValueError):
            audit.pairs(self.world(), dict(data, axis="z"))

    def test_mounts_fail_on_missing_or_double_support(self):
        cube("host1", [0, 0, 0])
        two = cube("host2", [0, 0.3, 0])
        cube("detail", [0.5, 0, 0], 0.2)
        rule = dict(target="detail", supports="host*")
        r = audit.mounts(self.world(), rule)
        self.assertEqual(r["status"], "fail")
        self.assertEqual(len(r["details"][0]["confirmed"]), 2)
        two.location.x = 4
        self.assertEqual(audit.mounts(self.world(), rule)["status"], "pass")
        self.assertEqual(audit.mounts(self.world(), dict(rule, count=1))["status"], "fail")
        self.assertEqual(audit.mounts(self.world(), dict(rule, target="none*"))["status"], "fail")

    def test_mounts_near_contact(self):
        cube("a", [0.62, 0, 0], 0.2)
        cube("b", [0, 0, 0])
        check = dict(target="a", supports="b", count=1)
        self.assertEqual(audit.mounts(self.world(), check)["status"], "fail")
        self.assertEqual(audit.mounts(self.world(), dict(check, tolerance=0.03))["status"], "pass")

    def test_assembly_groups_within_one_object(self):
        cube("a", [0, 0, 0])
        cube("b", [2, 0, 0])
        bpy.ops.object.select_all(action="SELECT")
        bpy.ops.object.join()
        ob = self.c.active_object
        ob.name = "pair"
        self.assertEqual(islands(self.world().surface("pair"))[0], 2)
        check = dict(target="*")
        result = assembly(self.world(), check)
        self.assertEqual((result["groups"], result["total_islands"], result["status"]), (2, 2, "fail"))
        cube("bridge", [1, 0, 0], 1.3)
        self.assertEqual(assembly(self.world(), check)["status"], "pass")
        self.assertEqual(assembly(self.world(), dict(check, limit=1))["status"], "uncertain")

    def test_contained_is_separate(self):
        cube("tiny", [0, 0, 0], 0.03)
        cube("shell", [0, 0, 0])
        r = assembly(self.world(), dict(target="*"))
        self.assertEqual(r["groups"], 2)

    def test_radial_clearance_bounds_and_missed_heights(self):
        cube("lining", [0, 0, 0], 1)
        cube("shell", [0, 0, 0], 1.4)
        cfg = dict(inner="lining", outer="shell", levels=[0, 0.3], rays=32, minimum=0.199, maximum=0.284)
        r = audit.layers(self.world(), cfg)
        self.assertEqual((r["status"], r["hits"], r["misses"]), ("pass", 64, 0))
        self.assertAlmostEqual(r["smallest"], 0.2, places=6)
        self.assertEqual(audit.layers(self.world(), dict(cfg, minimum=0.23))["status"], "fail")
        self.assertEqual(audit.layers(self.world(), dict(cfg, levels=[0, 3]))["status"], "uncertain")
        self.assertEqual(
            audit.layers(self.world(), dict(cfg, outer="lining", inner="shell"))["violations"], 64
        )

    def test_check_outputs_can_be_serialized(self):
        cube("A", [2, 0, 0])
        cube("B", [-2, 0, 0])
        w = self.world()
        checks = [
            dict(id="mirror", kind="pairs", target="*", count=1),
            dict(id="mount", kind="mounts", target="A", supports="B"),
            dict(id="group", kind="assembly", target="*"),
            dict(id="thickness", kind="layers", inner="A", outer="B", levels=[0]),
        ]
        out = evaluate(w, checks)
        p = self.folder / "result.json"
        dump(p, out)
        self.assertEqual([r["status"] for r in read(p).values()], ["pass", "fail", "fail", "uncertain"])


class Revisions(TestCase):
    def setUp(self):
        super().setUp()
        self.row = starter("hands", hands={"L": {"pose": "open", "spread": 0.64}, "R": {"pose": "point"}})
        self.receipt = make(self.row)
        self.root = bpy.data.collections["Astra.Guide"]
        self.left = bpy.data.objects["Guide.Hand.L.Skin"]
        self.right = bpy.data.objects["Guide.Hand.R.Skin"]
        self.delta = change(hands=dict(L=dict(pose="grace")))

    def test_shared_recipe_only_changes_requested_hand(self):
        before = save_signature()
        inventory = count()
        right_data = self.right.data
        left_material = self.left.data.materials[0]
        left_material.diffuse_color = (0.4, 0.5, 0.2, 1)
        meta = make(self.delta)
        self.assertEqual(count(), inventory)
        self.assertEqual(meta["recipe"]["hands"]["L"]["spread"], 0.64)
        self.assertEqual(self.right.data, right_data)
        self.assertEqual(self.left.data.materials[0], left_material)
        self.assertEqual(len(meta["updated"]), 6)
        self.assertTrue(all(n.startswith("Guide.Hand.L.") for n in meta["updated"]))
        self.assertNotEqual(save_signature(), before)
        self.assertEqual(self.left, bpy.data.objects[self.left.name])

    def test_revising_a_pose_replaces_an_old_curl(self):
        make(change(hands=dict(L=dict(curl=[0.1] * 5))))
        update = make(self.delta)
        self.assertNotIn("curl", update["recipe"]["hands"]["L"])
        self.assertEqual(layout(update["recipe"]).pins, update["pins"])

    def test_side_pose_overrides_common_curl(self):
        expected = layout(starter("hands", hands=dict(pose="point")))
        got = layout(starter("hands", hands=dict(curl=[0.08] * 5, L=dict(pose="point"))))
        for i in NAMES:
            for suffix in ("Tip", "Base"):
                key = "Hand.L." + i + "." + suffix
                np.testing.assert_array_equal(got.pins[key], expected.pins[key])

    def test_modified_right_unaffected_by_left_revision(self):
        self.right.data.vertices[0].co.x += 0.033
        self.right.data.update()
        original = local_vertices(self.right.data)
        make(self.delta)
        np.testing.assert_array_equal(original, local_vertices(self.right.data))
        self.fails("user edit", character=[change(hands=dict(R=dict(pose="open")))])

    def test_edits_detected_before_replacing_tints_or_uvs(self):
        a = self.left.data.color_attributes["Astra.tint"]
        old = tuple(a.data[3].color)
        a.data[3].color = (0.17, 0.21, 0.3, 1)
        self.fails("user edit", character=[self.delta])
        a.data[3].color = old
        self.left.data.uv_layers.new(name="My Details")
        self.fails("user edit", character=[self.delta])
        self.assertIn("My Details", self.left.data.uv_layers)

    def test_edits_detected_on_last_object_and_rollback(self):
        n = bpy.data.objects["Guide.Hand.L.Nail.Little"]
        n.data.vertices[-1].co[0] += 0.031
        n.data.update()
        before = save_signature(), self.root[KEY], self.left.data
        self.fails("user edit", character=[self.delta])
        self.assertEqual(before, (save_signature(), self.root[KEY], self.left.data))

    def test_groups_transform_modifiers_and_shape_keys(self):
        ob = self.left
        vg = ob.vertex_groups.new(name="weight")
        self.fails("user edit", character=[self.delta])
        ob.vertex_groups.remove(vg)
        m = ob.modifiers.new("extrude", "SOLIDIFY")
        self.fails("user edit", character=[self.delta])
        ob.modifiers.remove(m)
        ob.location.z += 0.01
        self.c.view_layer.update()
        self.fails("user edit", character=[self.delta])
        ob.location.z = 0
        self.c.view_layer.update()
        ob.shape_key_add(name="basis")
        self.fails("user edit", character=[self.delta])

    def test_hidden_part_collision_and_renaming(self):
        self.left.hide_set(True)
        self.fails("hidden", character=[self.delta])
        self.left.hide_set(False)
        self.fails("exists", character=[self.row])
        self.left.name = "Custom"
        self.fails("Missing", character=[self.delta])
        self.assertEqual(self.left.name, "Custom")

    def test_revision_guard_part_list_and_unsupported_changes(self):
        self.fails("part list", character=[change(hands=dict(nails=False))])
        self.fails("No generated", character=[change(hands=dict(R=dict(pose="point")))])
        for patch in (
            dict(quality="studio"),
            dict(origin=[0, 1, 2]),
            dict(style="frost"),
            dict(part="face"),
        ):
            self.fails("character revision", character=[change(**patch)])

    def test_abort_after_revision_and_steps_restores_metadata(self):
        before = save_signature(), self.root[KEY], count()
        self.fails(
            "targets",
            character=[self.delta],
            steps=[dict(targets=self.left.name, move=[0.1, 0, 0]), dict(targets=None, move=[1, 1, 1])],
        )
        self.assertEqual(before, (save_signature(), self.root[KEY], count()))
        make(self.delta)
        self.assertNotEqual(before[0], save_signature())

    def test_shared_mesh_is_rejected(self):
        another = self.left.copy()
        self.c.scene.collection.objects.link(another)
        self.c.view_layer.update()
        self.fails("user edit", character=[self.delta])
        self.assertEqual(self.left.data, another.data)

    def test_settings_only_change_invalidates_stale_previews(self):
        before = save_signature()
        path = self.folder / "old"
        preview(
            self.c,
            Project(),
            dict(size=96, views=["front"], variants=[dict(id="other", character=[self.delta])]),
            self.folder,
            path,
        )
        result = make(change(hands=dict(nails=True)))
        self.assertTrue(result["settings_only"])
        self.assertEqual(before, save_signature())
        self.assertEqual(result["updated"], [])
        with self.assertRaisesRegex(ValueError, "Stale"), Changes(self.c) as txn:
            choose(self.c, path, "other", txn)

    def test_repeated_revisions_free_only_generated_orphans(self):
        other = bpy.data.meshes.new("MyUnrelatedMesh")
        before = count()
        for pose in ("cup", "relaxed", "open", "grace"):
            make(change(hands=dict(L=dict(pose=pose))))
            self.assertEqual(before, count())
        self.assertEqual(other, bpy.data.meshes["MyUnrelatedMesh"])

    def test_saved_reopened_and_updated(self):
        src = self.folder / "手の再編集.blend"
        before = save_signature()
        bpy.ops.wm.save_as_mainfile(filepath=str(src), copy=True, compress=True)
        bpy.ops.wm.open_mainfile(filepath=str(src), load_ui=False, use_scripts=False)
        self.assertEqual(before, save_signature())
        meta = make(self.delta)
        _, saved = read_character(bpy.context, "Guide")
        self.assertEqual(meta["recipe"], saved["recipe"])
        self.assertNotEqual(before, save_signature())

    def test_variant_replay_independent_and_stale_rejected(self):
        project = Project(templates.project(self.row))
        cfg = dict(
            size=96,
            views=["front"],
            variants=[
                dict(id=key, character=[change(hands=dict(L=dict(pose=key)))]) for key in ("cup", "grace")
            ],
        )
        before = (self.root[KEY], count(), save_signature())
        out = self.folder / "preview"
        table = preview(self.c, project, cfg, self.folder, out)
        self.assertEqual(before, (self.root[KEY], count(), save_signature()))
        for row in table["candidates"]:
            with Changes(self.c) as txn:
                picked = choose(self.c, out, row["id"], txn)
                self.assertEqual(row["signature"], picked["after"])
            self.assertEqual(before, (self.root[KEY], count(), save_signature()))
        self.right.data.vertices[0].co.x += 0.04
        self.right.data.update()
        self.c.view_layer.update()
        with self.assertRaisesRegex(ValueError, "Stale"), Changes(self.c) as txn:
            choose(self.c, out, "cup", txn)

    def test_verify_or_rollback(self):
        p = Project(dict(checks=[dict(id="wrong", kind="pairs", target="Guide.Hand.*.Skin", count=2)]))
        before = save_signature(), self.root[KEY], count()
        with self.assertRaisesRegex(ValueError, "checks failed"), Changes(self.c) as txn:
            edit_report(self.c, p, dict(character=[self.delta]), self.folder, self.folder, txn, True)
        self.assertEqual(before, (save_signature(), self.root[KEY], count()))
        self.assertFalse((self.folder / "result.json").exists())


class Guiding(TestCase):
    def test_pose_targets_include_only_known_coordinates(self):
        row = starter(hand=dict(side="R", pose="open"))
        goal = layout(starter(hand=dict(side="R", pose="cup"))).pins
        target = {i: [v[0], None, v[2]] for i in NAMES if (v := goal["Hand.R." + i + ".Tip"])}
        out = fit(row, "R", target, rotation_limit=0)
        self.assertEqual(out["observations"], 10)
        self.assertEqual(out["settings"]["turn"], [0, 0, 0])
        self.assertEqual(out["settings"]["size"], 1)
        self.assertLess(out["after_rms"], out["before_rms"] * 0.3)
        with self.assertRaisesRegex(ValueError, "only one"):
            fit(row, "L", target)

    def test_predicted_landmarks_and_foreach_profile_agree(self):
        row = starter(
            "hands",
            origin=[0.6, -0.5, 3.2],
            scale=1.33,
            rotate=[8, 13, 38],
            hands=dict(L=dict(turn=[12, 0, 6], size=1.12, pose="point"), R=dict(pose="grace")),
            profiles=[
                dict(
                    match="Hand.*.Skin",
                    rows=[[-0.8, 1.16, 0.87, 0.02, 0.02, -0.82], [0, 0.98, 1.08, 0, 0, 0.01]],
                )
            ],
        )
        original = layout(row)
        data = fit(
            row, "L", {"Middle": [0.7, 0.0, 2.5], "Index": [0.76, None, 2.43]}, resize=True, size_limit=0.02
        )
        self.assertLessEqual(abs(data["settings"]["size"] - 1.12), 0.020001)
        other = copy.deepcopy(row)
        other["hands"]["L"].update(data["settings"])
        expected = layout(other)
        for name, pt in data["tips"].items():
            key = "Hand.L." + name + ".Tip"
            self.assertEqual(original.owners[key], "Hand.L.Skin")
            np.testing.assert_allclose(original.pins[key], pt["before"], atol=3e-7)
            np.testing.assert_allclose(expected.pins[key], pt["after"], atol=3e-7)
        np.testing.assert_allclose(data["wrist"]["before"], original.pins["Hand.L.Wrist"], atol=3e-7)

    def test_reject_missing_nonfinite_wrong_axis_and_unsafe_limits(self):
        row = starter()
        valid = dict(Middle=[0, 0, -0.53])
        for invalid in (
            {},
            dict(L={}),
            dict(L=dict(Thumb=[None, None, None])),
            dict(L=dict(Pinky=[1, 2, 3])),
            dict(L=dict(Index=[float("nan"), 1, 2])),
            dict(L=dict(Thumb=[0.5, 1])),
            dict(L=valid, size_limit=0.1),
            dict(L=valid, wrist_limit=0.15),
            dict(L=valid, rotation_limit=98),
            dict(L=valid, resize="yes"),
            dict(L=valid, regularity=0),
        ):
            with self.assertRaises(ValueError):
                propose(row, invalid)

    def test_world_space_guidance_for_full_figure(self):
        row = starter("figure")
        guide = read(ROOT / "examples" / "v3" / "fingertips.json")
        proposal = propose(row, guide)
        for r in proposal["measurements"]:
            self.assertLess(r["after_rms"], r["before_rms"] * 0.20)
            self.assertLessEqual(abs(r["settings"]["size"] - 1), guide["size_limit"] + 1.0e-7)
            shift = np.subtract(r["wrist"]["after"], r["wrist"]["before"])
            self.assertLessEqual(abs(shift).max(), guide["wrist_limit"] + 1.0e-7)
        left, right = proposal["measurements"]
        np.testing.assert_allclose(
            np.multiply(left["wrist"]["after"], [-1, 1, 1]), right["wrist"]["after"], atol=5.0e-6
        )

    def test_guidance_is_transient_and_frames_include_both_poses(self):
        make(starter("hands"))
        before = save_signature(), count()
        args = SimpleNamespace(name="Guide", guide=self.folder / "target.json")
        dump(args.guide, dict(L=dict(Index=[0.31, 0.135, -0.56]), R=dict(Middle=[-0.41, None, -0.47])))
        run(self.c, args, self.folder / "fit")
        self.assertEqual((save_signature(), count()), before)
        out = read(self.folder / "fit" / "fit.json")
        self.assertEqual(len(out["variants"]["frames"]), 4)
        self.assertEqual(
            {r["focus"] for r in out["variants"]["frames"]}, {"Guide.Hand.L.*", "Guide.Hand.R.*"}
        )
        data = preview(self.c, Project(), out["variants"], self.folder, self.folder / "sheet")
        self.assertTrue(all(not r["warnings"] for r in data["candidates"]))
        self.assertEqual((save_signature(), count()), before)

    def test_refuse_stale_working_hand(self):
        make(starter())
        args = SimpleNamespace(name="Guide", guide=self.folder / "goal.json")
        dump(args.guide, dict(L=dict(Index=[0.4, 0.19, -0.5])))
        skin = bpy.data.objects["Guide.Hand.L.Skin"]
        skin.data.vertices[0].co.z += 0.01
        skin.data.update()
        with self.assertRaisesRegex(ValueError, "user edit"):
            run(self.c, args, self.folder / "fit")
        self.assertFalse((self.folder / "fit").exists())

    def test_sleeve_follows_wrist_without_scaling_forearm(self):
        row = starter("figure", hands=dict(L=dict(wrist=[1.32, 0.086, 5.615]), R=dict(size=1.17)))
        g = layout(row)
        for side in ("L", "R"):
            np.testing.assert_allclose(
                g.pins["Sleeve." + side + ".Wrist"], g.pins["Hand." + side + ".Wrist"], atol=1.0e-7
            )
        self.assertEqual(g.pins["Hand.R.Wrist"], [-1.3, -0.037, 5.739])
        self.assertEqual(set(g.owners.values()) - set(g.pieces), set())

    def test_pose_preserves_face_lengths_and_inspection_angles(self):
        base = starter("portrait", origin=[2, 3, 0.14], rotate=[13, 24, -8], scale=0.5)
        alt = dict(base, outfit=dict(head_turn=[7.0, -6.0, 23.0]))
        first, second = layout(base), layout(alt)

        def vec(g):
            return np.subtract(g.pins["Face.L.Eye.Iris"], g.pins["Face.R.Eye.Iris"])

        self.assertGreater(np.linalg.norm(vec(first) - vec(second)), 0.01)
        self.assertAlmostEqual(np.linalg.norm(vec(first)), np.linalg.norm(vec(second)), places=6)
        self.assertAlmostEqual(
            (vec(second) / np.linalg.norm(vec(second))) @ basis(views(alt)[0])[0], 1, places=6
        )
        np.testing.assert_array_equal(
            first.pieces["Jacket.Bolero"].points, second.pieces["Jacket.Bolero"].points
        )

    def test_invalid_head_turn(self):
        from astra_modeler.character.pose import angles

        for degrees in ([18, 0, 0], [0, -16, 0], [0, 0, 35], [1, 2]):
            with self.assertRaises(ValueError):
                angles(dict(outfit=dict(head_turn=degrees)))


class Construction(TestCase):
    def test_local_character_names_and_limits(self):
        for name in ("", "../name", "No.Dots", "bad*", "a" * 23, "漢" * 9):
            self.fails("letters", character=[dict(name=name, part="hand")])
        result = make(dict(name="星の配達人", part="hand", quality="draft"))
        self.assertEqual(result["objects"], 6)
        self.assertIn("Astra.星の配達人", bpy.data.collections)

    def test_malformed_options_do_not_create_data(self):
        cases = [
            starter("bad"),
            starter(hand=dict(side="right")),
            starter("lock", lock=dict(path=[[1, 1, 1, 0], [2, 2, 2, 0]])),
            starter("hand", hand=dict(curl=[0, 0.8, 1.1, 0.2, 0])),
            starter("hand", hand=dict(nails=0)),
            starter(style="none"),
            dict(starter(), quality="unknown"),
            starter(scale=0.0001),
            starter("skirt", skirt=dict(lace=True, lining=False)),
            starter("skirt", skirt=dict(folds=0)),
            starter(palette=dict(iris="red")),
            starter("hands", hands=dict(L=False)),
            starter("face", face=dict(gaze=[0.3, 1.05])),
            starter("lock", lock=dict(path=[[0, 0, 0, 0.1], [1, 2, 3, 0.2]], twist=[3])),
        ]
        for row in cases:
            with self.subTest(row=row):
                self.fails(".", character=[row])

    def test_cleanup_when_new_objects_are_followed_by_error(self):
        other = cube("KeepMe", [0, 0, 0])
        before = (count(), save_signature())
        self.fails("exists", character=[starter(), starter()])
        self.fails("targets", character=[starter("hand")], steps=[dict(targets=None, reflect={})])
        self.assertEqual(before, (count(), save_signature()))
        self.assertEqual(other, bpy.data.objects["KeepMe"])

    def test_budget_guard_before_link(self):
        initial = count()
        with self.assertRaisesRegex(ValueError, "budget"), Changes(self.c) as txn:
            txn.vertex_budget = 30
            run_edit(txn, character=[starter()])
        self.assertEqual(initial, count())

    def test_optional_layers_and_nails(self):
        row = starter("hands", hands=dict(L=dict(nails=False)))
        out = make(row)
        self.assertEqual(out["objects"], 7)
        p = Project(templates.project(row))
        checks = evaluate(World(self.c, p, paint=False))
        self.assertTrue(all(r["status"] == "pass" for r in checks.values()))
        self.assertIn("nails_R", checks)
        self.assertNotIn("nails_L", checks)
        self.assertNotIn("nail_count", checks)

    def test_all_paired_sides_in_rotated_scene(self):
        row = starter("hands", rotate=[13, 74, 34], scale=0.14, origin=[1, 2, 1])
        make(row)
        checks = evaluate(World(self.c, Project(templates.project(row)), paint=False))
        self.assertEqual(checks["nail_count"]["status"], "pass")
        self.assertTrue(all(r["status"] == "pass" for r in checks.values()))

    def test_rotated_layer_order(self):
        row = starter(
            "skirt",
            rotate=[71, 56, -7],
            scale=0.2,
            origin=[2, 5, -4],
            skirt=dict(lace=False),
            profiles=[dict(match="Skirt.*", rows=[[-3, 1, 1, 0.02, 0, -2.5], [0, 1, 1, 0.02, 0, 0]])],
        )
        make(row)
        checks = evaluate(World(self.c, Project(templates.project(row)), paint=False))
        self.assertEqual(checks["order"]["hits"], 1920)
        self.assertEqual(checks["order"]["status"], "pass")

    def test_lock_uses_local_path_with_rotated_origin(self):
        row = starter(
            "lock",
            origin=[1, 2, 3],
            scale=2,
            rotate=[0, 0, 90],
            lock=dict(
                path=[[0, 0, 0, 0.09], [0.1, 0.06, -0.25, 0.08], [0.2, 0, -0.5, 0]],
                twist=[0, 5, -8],
                grooves=7,
            ),
        )
        row["profiles"] = [dict(match="Lock.Strand", rows=[[-1, 1, 1, 0.1, 0, -1], [0, 1, 1, 0.1, 0, 0]])]
        out = make(row)
        np.testing.assert_allclose(out["pins"]["Lock.Strand.Root"], [1, 2.2, 3], atol=1e-6)
        np.testing.assert_allclose(out["pins"]["Lock.Strand.Tip"], [1, 2.6, 2], atol=1e-6)

    def test_skin_is_one_closed_quad_surface_and_nails_remain_separate(self):
        make(starter("hand"))
        w = World(self.c, paint=False)
        skin = w.surface("Guide.Hand.L.Skin")
        self.assertEqual(islands(skin)[0], 1)
        self.assertTrue(all(len(q.vertices) == 4 for q in w.all[skin.name].data.polygons))
        mesh = w.all[skin.name].data
        counts = np.bincount(array(mesh.loops, "edge_index", 1, np.int32))
        np.testing.assert_array_equal(counts, np.full(len(mesh.edges), 2))
        self.assertEqual(len(w.resolve("Guide.Hand.L.Nail.*")), 5)

    def test_apply_changes_to_one_eye_component_with_other_parts_locked(self):
        make(starter("face"))
        ob = bpy.data.objects["Guide.Face.Head"]
        ob.data.vertices[0].co.z -= 0.0004
        before = local_vertices(ob.data)
        result = make(change(face=dict(gaze=[0.2, 0.05])))
        self.assertEqual(len(result["updated"]), 10)
        np.testing.assert_array_equal(before, local_vertices(ob.data))
        self.fails("user edit", character=[change(face=dict(jaw=0.91))])

    def test_guarded_head_turn_clearance_and_custom_guides(self):
        row = starter("portrait", outfit=dict(head_turn=[3, 6, -13]))
        receipt = make(row)
        results = evaluate(World(self.c, Project(templates.project(row)), paint=False))
        self.assertTrue(
            all(r["status"] == "pass" for r in results.values()),
            [k for k, r in results.items() if r["status"] != "pass"],
        )
        self.assertTrue(receipt["hair_displacements"])
        self.assertEqual(results["hair_clear"]["intersections"], 0)

    def test_custom_lock_added_and_missing_match_rejected(self):
        shape = templates.recipe(part="lock")["lock"]
        row = starter("hair", hair=dict(guides=[shape], style="bob"))
        g = layout(row)
        self.assertIn("Hair.Custom01.Strand", g.pieces)
        self.assertIn("Hair.Custom01.Strand.Tip", g.pins)
        self.assertNotIn("Hair.Custom02.Strand", g.pieces)

    def test_full_hand_pose_catalog(self):
        for pose in POSES:
            row = starter("hand", hand=dict(pose=pose))
            with self.subTest(pose=pose), Changes(self.c) as txn:
                run_edit(txn, character=[row])
                result = evaluate(World(self.c, Project(templates.project(row)), paint=False))
                self.assertTrue(all(r["status"] == "pass" for r in result.values()), pose)


class Drawing(TestCase):
    def camera(self, view="front", scale=240):
        return Camera(view, [0, 0, 0], scale, 440, 448, 20)

    def test_face_pins_match_the_builder_after_profiles_pose_and_rotation(self):
        ref = read(ROOT / "examples/v3/courier.json")["character"][0]
        row = {
            **ref,
            "quality": "draft",
            "rotate": [-6, 11, 27],
            "scale": 1.054,
            "origin": [2, -0.54, 0.77],
        }
        built = layout(row)
        for key, value in drawing.facial_points(row, row["face"], row["outfit"]["head_turn"]).items():
            self.assertIn(built.owners[key], built.pieces)
            np.testing.assert_allclose(value, built.pins[key], atol=1e-7)

    def test_fit_face_from_oblique_drawings_and_recheck_actual_geometry(self):
        p = starter("face")
        end = starter("face", face=dict(eye_height=-0.019, gaze=[0.34, -0.22], smile=-0.14, nose=1.18))
        source, expected = layout(p), layout(end)
        cameras = {
            k: self.camera(v) for k, v in (("a", dict(yaw=8, pitch=-16)), ("b", dict(yaw=81, pitch=12)))
        }
        points = [
            "Face.Nose",
            "Face.L.Eye.Iris",
            "Face.R.Eye.Iris",
            "Face.Lip",
            "Face.SmileL",
            "Face.SmileR",
            "Face.R.Eye.Upper",
        ]
        marks = {
            k: {n: cam.project(expected.pins[n]).tolist() for n in points} for k, cam in cameras.items()
        }
        guide = dict(
            marks=marks, face=dict(adjust=["eye_height", "smile", "gaze", "nose"], regularity=0.0006)
        )
        recipe, progress = drawing.propose(p, guide, cameras, source.pins)
        self.assertGreater(progress["face"], 0)
        update = recipe["character"][0]
        self.assertEqual(set(update["face"]), set(end["face"]))
        result = layout({**p, "face": update["face"]})
        report = drawing.errors(guide, cameras, source.pins, result.pins)
        self.assertLess(report["after_rms_px"], 0.1)
        self.assertGreater(report["before_rms_px"], 3)
        self.assertEqual(set(report["geometry"].values()), {"multi_view"})
        self.assertEqual(report["conflicts"], [])

    def test_no_depth_claims_for_repeated_or_opposite_views(self):
        p = {"Face.Nose": [0, -0.5, 0]}
        for yaw, result in (
            (0, "depth_ambiguous"),
            (180, "depth_ambiguous"),
            (1, "unstable_angles"),
            (90, "multi_view"),
        ):
            cams = {"a": self.camera(), "b": self.camera(dict(yaw=yaw))}
            guide = {
                "marks": {k: {"Face.Nose": cam.project(p["Face.Nose"]).tolist()} for k, cam in cams.items()}
            }
            obs = drawing.errors(guide, cams, p, p)
            self.assertEqual(obs["geometry"]["Face.Nose"], result)
            self.assertFalse(obs["conflicts"])
            guide["marks"]["b"]["Face.Nose"][1] += 9.0
            err = drawing.errors(guide, cams, p, p)
            self.assertEqual(err["conflicts"][0]["pin"], "Face.Nose")
            self.assertGreater(err["conflicts"][0]["gap"], err["conflicts"][0]["allowed"])
            self.assertEqual(drawing.errors(guide, cams, p, p, dict(a=7, b=3))["conflicts"], [])

    def test_marking_right_hand_only_retains_left_and_independent_side_controls(self):
        row = starter("hands", hands=dict(R=dict(pose="cup", nail_size=0.9)))
        src = make(row)
        target = layout(starter("hands", hands=dict(R=dict(pose="grace"))))
        cam = self.camera(dict(yaw=-29, pitch=17), scale=196)
        marks = {
            "Hand.R." + k + ".Tip": cam.project(target.pins["Hand.R." + k + ".Tip"]).tolist() for k in NAMES
        }
        guide = dict(marks={"first": marks})
        recipe, steps = drawing.propose(row, guide, {"first": cam}, src["pins"])
        self.assertGreater(steps["Hand.R"], 0)
        self.assertEqual(list(recipe["character"][0]["hands"]), ["R"])
        signature = save_signature()
        with Changes(self.c) as txn:
            receipt = run_edit(txn, **recipe)["character"][0]
            self.assertTrue(all(".Hand.R." in n for n in receipt["updated"]))
            self.assertEqual(receipt["recipe"]["hands"]["R"]["nail_size"], 0.9)
            err = drawing.errors(guide, {"first": cam}, src["pins"], receipt["pins"])
            self.assertLess(err["after_rms_px"], err["before_rms_px"] * 0.28)
        self.assertEqual(signature, save_signature())

    def test_reject_wrong_landmark_coordinates_options_and_pose(self):
        cams = dict(a=self.camera())
        pins = {"Face.Nose": [0, -0.5, 0], "Hand.L.Wrist": [0, 0, 0], "Hand.L.Index.Tip": [0, 0, -0.2]}
        basic = {"a": {"Face.Nose": [219, 224]}}
        for guide in (
            {"marks": {}},
            {"marks": {"b": {}}},
            {"marks": {"a": {"missing": [4, 4]}}},
            {"marks": {"a": {"Face.Nose": [440, 60]}}},
            {"marks": {"a": {"Face.Nose": [2, None]}}},
            dict(marks=basic, face=dict(adjust=["width", "width"])),
            dict(marks=basic, hands={}),
            dict(marks=basic, face=dict(adjust=["head_turn"])),
            dict(marks=basic, face=dict(regularity=0)),
            dict(marks={"a": {"Hand.L.Wrist": [23, 24]}}),
            dict(marks={"a": {"Hand.L.Index.Tip": [3, 2]}}, hands={"resize": "yes"}),
        ):
            with self.subTest(guide=guide), self.assertRaises(ValueError):
                drawing.propose(starter("face"), guide, cams, pins)

    def test_caption_board_round_trip_and_no_modification(self):
        row = starter("face")
        src = make(row)
        original = save_signature()
        p = self.project()
        folder = self.folder / "board"
        args = SimpleNamespace(name="Guide", ids=None, guide=None)
        info = trace.run(self.c, args, p, folder)
        self.assertFalse(info["proposed"])
        page = (folder / "board.html").read_text(encoding="utf8")
        self.assertIn("Face.R.Eye.Iris", page)
        self.assertNotIn("__ASTRA_BOARD__", page)
        self.assertFalse((folder / "variants.json").exists())
        doc = read(folder / "trace.json")
        guide = read(folder / "guide.json")
        guide["marks"] = {"image": {"Face.Lip": [96.3, 133.5]}}
        args.guide = self.folder / "points.json"
        dump(args.guide, guide)
        proposal = self.folder / "trial"
        info = trace.run(self.c, args, p, proposal)
        self.assertTrue(info["proposed"])
        self.assertLess(info["after_rms_px"], info["before_rms_px"])
        self.assertEqual(info["depth_ambiguous"], ["Face.Lip"])
        updated = read(proposal / "trace.json")
        self.assertEqual(updated["stamp"], doc["stamp"])
        self.assertEqual(read_character(self.c, "Guide")[1]["pins"], src["pins"])
        self.assertEqual(original, save_signature())
        self.assertEqual(read(proposal / "variants.json")["variants"][0]["id"], "traced")
        p.refs[0]["scale"] += 1
        with self.assertRaisesRegex(ValueError, "another recipe"):
            trace.run(self.c, args, p, self.folder / "stale")
        self.assertFalse((self.folder / "stale").exists())

    def project(self):
        path = self.folder / "設定.png"
        png(path, np.full((200, 190, 3), 215, np.uint8))
        return Project(
            dict(references=[dict(id="image", image=path.name, view="front", center=[0, 0, 0], scale=120)]),
            self.folder,
        )

    def test_generated_pending_and_structure_only_are_not_targets(self):
        make(starter("hand"))
        world = World(self.c, self.project())
        reference = world.project.refs[0]
        self.assertEqual(list(trace.references(world, None)), ["image"])
        for update in (
            dict(status="pending"),
            dict(status="rejected"),
            dict(purpose="structure"),
            dict(trust="generated", camera_confirmed=True, purpose="measurement", status="accepted"),
        ):
            world.project.refs[0] = {**reference, **update}
            with self.assertRaisesRegex(ValueError, "Generated"):
                trace.references(world, ["image"])
        world.project.refs[0] = reference
        with self.assertRaises(ValueError):
            trace.references(world, ["image", "x"])
        reference["sha256"] = "1" * 64
        with self.assertRaisesRegex(ValueError, "changed"):
            trace.references(world, None)

    def test_no_change_is_a_valid_observation(self):
        row = starter("face")
        pins = layout(row).pins
        cam = self.camera()
        guide = {"marks": {"a": {"Face.L.Eye.Iris": cam.project(pins["Face.L.Eye.Iris"]).tolist()}}}
        proposal, _ = drawing.propose(row, guide, {"a": cam}, pins)
        self.assertIsNone(proposal)

    def test_specific_controls_and_wrist_bounds(self):
        row = starter("figure")
        # A single selected view changes the wrist only if the controls explicitly allow it.
        cam = Camera("front", [0, 0, 4.9], 45, 512, 512, 20)
        target = {"Hand.L.Index.Tip": [327, 251], "Hand.L.Wrist": [316, 222]}
        obs = [(k, cam, xy) for k, xy in target.items()]
        with self.assertRaisesRegex(ValueError, "Wrist"):
            drawing.hand_fit(row, "L", obs, {"wrist_limit": 0})
        update, _ = drawing.hand_fit(row, "L", obs, {"wrist_limit": 0.05})
        self.assertLessEqual(max(abs(np.array(update["wrist"]) - [1.30, -0.037, 5.739])), 0.05001)

    def test_hand_guide_rejects_manual_geometry(self):
        make(starter("hand"))
        bpy.data.objects["Guide.Hand.L.Skin"].data.vertices[0].co.x += 0.001
        with self.assertRaisesRegex(ValueError, "user edit"):
            trace.run(
                self.c,
                SimpleNamespace(name="Guide", ids=None, guide=None),
                self.project(),
                self.folder / "board",
            )


if __name__ == "__main__":
    print("BLENDER", bpy.app.version_string, "ASTRA", templates.__file__)
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    )
    if not result.wasSuccessful():
        raise AssertionError("Astra character test failures")
