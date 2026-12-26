# SPDX-License-Identifier: GPL-3.0-or-later
"""Blender integration tests for registered tools. No pip dependencies."""

import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

ROOT = Path(os.environ.get("ASTRA_TEST_ROOT", Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(ROOT))

import astra_modeler
from astra_modeler import diagnostics as diag
from astra_modeler import library
from astra_modeler.forms import curve_recipe
from astra_modeler.images import png
from astra_modeler.landmarks import solve
from astra_modeler.motion import Changes, execute, rigid_residual
from astra_modeler.observe import dump, fresh, observe
from astra_modeler.projection import Camera, World, basis, triangle_tree
from astra_modeler.registration import align, component, image_data, reference_arrays
from astra_modeler.requests import analyze, retry
from astra_modeler.review import inspect
from astra_modeler.scene import local_vertices
from astra_modeler.sheet_ui import check_source, region_from_points
from astra_modeler.spec import Index, Project, digest, fingerprint, identifier, read
from astra_modeler.variants import choose, preview, signature

C = bpy.context


def box(name="Box", at=(0, 0, 0), size=2):
    bpy.ops.mesh.primitive_cube_add(size=size, location=at)
    o = C.object
    o.name = name
    return o


def mesh(name, pts, tris):
    m = bpy.data.meshes.new(name)
    m.from_pydata(pts, [], tris)
    m.update()
    ob = bpy.data.objects.new(name, m)
    C.scene.collection.objects.link(ob)
    C.view_layer.update()
    return ob


def model_image(path, second=False):
    rgb = np.full((96, 128, 3), 255, np.uint8)
    rgb[24:72, 40:88] = [39, 125, 231] if not second else [14, 92, 199]
    png(path, rgb)
    return rgb


def sample_ref(path, **kw):
    return dict(dict(id="image", image=str(path), view="front", center=[0, 0, 0], scale=24), **kw)


def simple_path(name="Pipe", **more):
    return dict(dict(kind="sweep", name=name, path=[[0, 0, 0], [0, 0, 2]], sides=8, steps=3), **more)


class Case(unittest.TestCase):
    def setUp(self):
        if C.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        C.view_layer.update()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.source = self.base / "絵 1.png"
        self.reply = self.base / "絵 2.png"
        self.rgb = model_image(self.source)
        model_image(self.reply, True)

    def shapes(self, rows, txn):
        return execute(C, txn, Project(), dict(shapes=rows), self.base)

    def step(self, txn, *steps, project=None):
        return execute(C, txn, project or Project(), dict(steps=list(steps)), self.base)

    def block(self):
        return Project(
            dict(
                references=[sample_ref(self.source)],
                subject="銀の箱",
                parts=dict(
                    box=dict(
                        objects="Box",
                        label="部品",
                        priority=4,
                        views=["front", "back", "right"],
                        isolate=True,
                    )
                ),
            )
        )


class Schema(Case):
    def test_reference_flags_cannot_be_strings_or_integers(self):
        for value in ("false", "true", 0, 1, None, [], {}):
            for field in ("camera_confirmed", "isolated"):
                ref = sample_ref(self.reply, trust="generated", status="accepted", **{field: value})
                with self.assertRaisesRegex(ValueError, field):
                    Project(dict(references=[ref]))
            for field in ("optional", "coverage", "isolate"):
                with self.assertRaisesRegex(ValueError, field):
                    Project(dict(parts={"test": dict(objects="Box", **{field: value})}))
            with self.assertRaisesRegex(ValueError, "allow_isolation"):
                Project(dict(coverage=dict(allow_isolation=value)))

    def test_ids_and_unknown_fields(self):
        for bad in ["", "?", "..", "NUL", "lpt1", "Astr/a", "a" * 64, None]:
            with self.assertRaises(ValueError):
                identifier(bad)
        for bad in [
            dict(parts={"box": "1", "Box": "1"}),
            {"proejct": True},
            {"format": "other"},
            {"references": [dict(id="abc", image="a", scope=["oops"])]},
        ]:
            with self.assertRaises(ValueError):
                Project(bad)

    def test_json_rejects_duplicates_and_nonfinite(self):
        p = self.base / "bad.json"
        for raw in ['{"a":1,"a":2}', '{"x": NaN}', "[]", '{"n":1e400}']:
            p.write_text(raw)
            with self.assertRaises(ValueError):
                read(p)

    def test_selectors(self):
        box("Hair 2")
        box("Hair 1")
        box("Hair *")
        box("@symbol")
        p = Project(dict(parts=dict(fold=["Hair ?", "=@symbol"], all=["@fold", "Hair 2"])))
        i = Index(C, p)
        self.assertEqual(i.resolve("@all"), ["@symbol", "Hair *", "Hair 1", "Hair 2"])
        self.assertEqual(i.resolve("Hair *"), ["Hair *"])
        self.assertEqual(i.resolve("#" + C.object.users_collection[0].name), i.names)
        self.assertEqual(i.resolve("Nope", allow_empty=True), [])
        for key in ["@oops", "Ghost", "#Ghost", ["Hair 1", "Ghost"]]:
            with self.assertRaises(ValueError):
                i.resolve(key)
        q = Project(dict(parts=dict(loop="@other", other="@loop")))
        with self.assertRaisesRegex(ValueError, "Cyclic"):
            Index(C, q).resolve("@loop")

    def test_fresh_publish_is_all_or_nothing(self):
        dest = self.base / "report"
        with self.assertRaises(ValueError), fresh(dest) as f:
            dump(f / "one.json", {"ok": 1})
            raise ValueError
        self.assertFalse(dest.exists())
        with fresh(dest) as f:
            dump(f / "two.json", {"x": 2})
        with self.assertRaises(FileExistsError), fresh(dest):
            pass
        self.assertEqual(read(dest / "two.json"), {"x": 2})


class Registration(Case):
    def test_triangle_transfer_matches_indices_depth_and_overlap(self):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=40, ring_count=25)
        obj = World(C).scene
        self.assertGreater(len(obj.tris), 512)
        self.assertTrue(obj.tris.flags.c_contiguous and obj.points.flags.c_contiguous)
        for points, indices in [
            (obj.points, obj.tris),
            (np.asfortranarray(obj.points), obj.tris),
            (obj.points.astype(np.float32), obj.tris.astype(np.int64)),
        ]:
            expected = BVHTree.FromPolygons(points, indices, all_triangles=True)
            actual = triangle_tree(points, indices)
            for view in ["front", "left", dict(yaw=-27, pitch=42)]:
                cam = Camera(view, [0, 0, 0], 28, 80, 80, 15)
                for first, second in zip(cam.rays(expected), cam.rays(actual)):
                    np.testing.assert_array_equal(first, second)
            other = BVHTree.FromPolygons(points + [0.23, 0.05, 0.89], indices, all_triangles=True)
            self.assertEqual(sorted(expected.overlap(other)), sorted(actual.overlap(other)))

    def test_angles_and_inverse(self):
        for direction in ["top", "right", "back", "front", "bottom", dict(yaw=27, pitch=16, roll=-7)]:
            a = basis(direction)
            np.testing.assert_allclose(a @ a.T, np.eye(3), atol=1e-12)
            cam = Camera(direction, [0.71, 0.92, 1.01], 19, 121, 73, 56)
            pixel = np.array([27.5, 21.5])
            np.testing.assert_allclose(cam.project(cam.lift(pixel)), pixel)
            self.assertAlmostEqual(cam.delta([10, -9]) @ a[2], 0.0)
        np.testing.assert_allclose(basis("front")[1], [0, 0, 1])
        np.testing.assert_allclose(basis("right")[0], [0, 1, 0], atol=1e-12)
        with self.assertRaises(ValueError):
            basis(dict(yaw=0, pitch=95))

    def test_byte_colors_and_crop_orientation(self):
        self.rgb[8, 13] = [17, 109, 232]
        png(self.source, self.rgb)
        before = len(bpy.data.images)
        rgb, alpha = image_data(self.source)
        np.testing.assert_array_equal(rgb, self.rgb)
        self.assertTrue((alpha == 1.0).all())
        ref = sample_ref(self.source, crop=[8, 5, 72, 60], threshold=240)
        out, bw = reference_arrays(Project(), ref)
        self.assertEqual(out[3, 5].tolist(), [17, 109, 232])
        self.assertEqual(bw.sum(), 40 * 41)
        self.assertEqual(len(bpy.data.images), before)
        ref["crop"] = [127, 5, 8, 8]
        with self.assertRaises(ValueError):
            reference_arrays(Project(), ref)

    def test_disconnected_and_mask(self):
        a = np.zeros((64, 70), bool)
        a[2:11, 3:13] = True
        a[11:25, 13:41] = True
        self.assertEqual(component(a).sum(), 14 * 28)
        self.assertFalse(component(a & False).any())
        mask = np.zeros_like(self.rgb)
        mask[:, 4:12] = 255
        png(self.reply, mask)
        rgb, bw = reference_arrays(Project(), sample_ref(self.source, mask=str(self.reply)))
        self.assertEqual(bw.sum(), 96 * 8)
        self.assertEqual(rgb.shape, (96, 128, 3))

    def test_calibration_and_known_offset(self):
        o = box(at=(0.25, 0, 0.125))
        anchors = [dict(point=[-1, 0, -1], pixel=[40, 72]), dict(point=[1, 0, 1], pixel=[88, 24])]
        ref = dict(
            id="figure",
            image=str(self.source),
            anchors=anchors,
            landmarks=[dict(object=o.name, pixel=[64, 48])],
        )
        w = World(C, Project(dict(references=[ref])))
        r = align(w, self.base)["figure"]
        self.assertAlmostEqual(r["camera"]["scale"], 24.0)
        m = r["markers"][0]
        np.testing.assert_allclose(m["delta_px"], [-6, 3])
        np.testing.assert_allclose(m["world_delta_in_plane"], [-0.25, 0, -0.125])
        o.location.y = 6
        o.location.x = o.location.z = 0
        w = World(C, Project(dict(references=[ref])))
        r2 = align(w, locked={"figure": r["camera"]})["figure"]
        self.assertEqual(r2["calibration"]["method"], "locked")
        self.assertEqual(r2["iou"], 1)
        self.assertAlmostEqual(r2["markers"][0]["error_px"], 0.0)
        self.assertLess(r["iou"], r2["iou"])
        self.assertTrue((self.base / "figure.match.png").is_file())

    def test_bounds_fit_and_invalid_locked_size(self):
        box()
        w = World(C, Project(dict(references=[dict(id="a", image=str(self.source))])))
        r = align(w)["a"]
        self.assertEqual(r["iou"], 1.0)
        self.assertTrue(r["warnings"])
        with self.assertRaisesRegex(ValueError, "shapes differ"):
            align(w, locked={"a": dict(r["camera"], width=50)})

    def test_trust_and_camera_gate(self):
        box()
        refs = [sample_ref(self.source)]
        for key, over in (
            ("pending", {}),
            ("unconfirmed", dict(status="accepted")),
            ("denied", dict(status="rejected")),
            ("structure", dict(purpose="structure", status="accepted", camera_confirmed=True)),
            ("omitted", dict(status="accepted", camera_confirmed=True)),
            ("ok", dict(status="accepted", camera_confirmed=True, purpose="measurement")),
        ):
            refs.append(sample_ref(self.reply, id=key, trust="generated", **over))
        w = World(C, Project(dict(references=refs)))
        self.assertEqual(set(align(w)), {"image", "ok"})
        with self.assertRaisesRegex(ValueError, "unconfirmed"):
            align(w, ids=["unconfirmed"])


class LandmarkTests(Case):
    def project(self, other="right", goal=(53, 49), generated=()):
        refs = []
        for key, view, pixel in (("main", "front", [70, 49]), ("second", other, list(goal))):
            m = dict(label="lens", object="Box", pixel=pixel)
            rec = sample_ref(self.source, id=key, landmarks=[m], view=view, scale=20, tolerance=1)
            if key in generated:
                rec.update(
                    trust="generated", camera_confirmed=True, status="accepted", purpose="measurement"
                )
            refs.append(rec)
        return Project(dict(references=refs))

    def test_two_views_and_replay(self):
        box()
        p = self.project()
        first = align(World(C, p))
        r = solve(first)[0]
        self.assertEqual(r["status"], "resolved")
        np.testing.assert_allclose(r["delta"], [0.3, -0.55, -0.05], atol=1e-6)
        with Changes(C) as txn:
            execute(C, txn, p, r["preview_recipe"], self.base)
            check = solve(align(World(C, p), locked=first))[0]
            np.testing.assert_allclose(check["delta"], np.zeros(3), atol=1e-6)

    def test_no_guess_for_depth_or_bad_labels(self):
        box()
        for p, expected in [
            (self.project("back", (58, 49)), "depth_ambiguous"),
            (self.project(dict(yaw=0.6)), "unstable_angles"),
            (self.project(goal=(53, 63)), "inconsistent"),
        ]:
            r = solve(align(World(C, p)))[0]
            self.assertEqual(r["status"], expected)
            self.assertIsNone(r["delta"])
            self.assertNotIn("preview_recipe", r)
        p = self.project()
        p.refs[1]["landmarks"][0]["vertex"] = 1
        self.assertEqual(solve(align(World(C, p)))[0]["status"], "different_targets")
        p.refs[1]["landmarks"] *= 2
        self.assertEqual(solve(align(World(C, p)))[0]["status"], "duplicate_label")

    def test_primary_never_uses_inferred_coordinates(self):
        box()
        for group, expected in [(("second",), "depth_ambiguous"), (("main", "second"), "generated_only")]:
            r = solve(align(World(C, self.project(generated=group))))[0]
            self.assertEqual(r["status"], expected)
            self.assertNotIn("preview_recipe", r)

    def test_unresolved_marker_to_view_request(self):
        box()
        p = self.project("back", (58, 49))
        row = solve(align(World(C, p)))[0]
        hint = row["request_hint"]
        self.assertTrue(hint["needs_primary_for_measurement"])
        self.assertEqual(hint["depth_from"], "main")
        p.data["coverage"] = dict(views=["front", "back", "right"])
        plan = analyze(p, depth_from=hint["depth_from"])
        self.assertEqual(plan["reference_requests"][0]["view"], "right")
        bad = solve(align(World(C, self.project(goal=(53, 63)))))[0]
        self.assertNotIn("request_hint", bad)

    def test_lock_rejects_replaced_evidence(self):
        box()
        p = self.project()
        initial = align(World(C, p))
        model_image(self.source, True)
        with self.assertRaisesRegex(ValueError, "calibration changed"):
            align(World(C, p), locked=initial)


class Checks(Case):
    def test_first_hit_vs_multiple_occluders(self):
        box("Gem")
        box("Inner", (0, -2.5, 0))
        box("Hair", (0, -5, 0))
        w = World(C)
        rule = dict(id="gem", kind="visible", target="Gem", view="front", size=96, minimum=0.75)
        r = diag.evaluate(w, [rule], self.base)["gem"]
        self.assertEqual(r["status"], "fail")
        self.assertEqual(r["visible"], 0)
        self.assertEqual(r["occluders"][0]["object"], "Hair")
        self.assertEqual([v["object"] for v in r["blocking_layers"]["objects"]], ["Hair", "Inner"])
        self.assertEqual(r["blocking_layers"]["samples"], 4096)
        self.assertTrue((self.base / r["evidence"]).is_file())
        r = diag.evaluate(
            w, [dict(kind="angles", id="gem", target="Gem", views=["front", "back"], floor=0.05, size=64)]
        )["gem"]
        self.assertAlmostEqual(r["fraction"], 0.5)
        self.assertEqual(r["status"], "fail")

    def test_empty_or_clipped_is_inconclusive(self):
        box()
        w = World(C)
        for center in [[0, 0, 0], [9, 0, 0], [-9, 0, 0], [0, 0, -9]]:
            r = diag.evaluate(
                w, [dict(id="a", kind="visible", target="Box", scale=90, size=64, center=center)]
            )["a"]
            self.assertEqual(r["status"], "uncertain")
        with self.assertRaisesRegex(ValueError, "distinct"):
            diag.evaluate(
                w, [dict(kind="angles", id="a", target="Box", views=["front", dict(yaw=360)], size=64)]
            )

    def test_contacts_and_gap_bounds(self):
        box("Anchor")
        box("Air", (3, 0, 0))
        box("Part", (0.75, 0, 0.25))
        w = World(C)
        r = diag.evaluate(
            w,
            [
                dict(id="a", kind="touch", a="Air", b="Anchor", tolerance=0.5),
                dict(id="b", kind="touch", a="Air", b="Anchor", tolerance=1),
                dict(id="c", kind="apart", a="Part", b="Anchor"),
                dict(id="d", kind="center", a="Part", b="Anchor", axes="z", tolerance=0.3),
            ],
        )
        self.assertEqual([i["status"] for i in r.values()], ["fail", "pass", "fail", "pass"])
        self.assertEqual(r["a"]["details"][0]["gap_lower_bound"], 1)
        self.assertEqual(r["a"]["details"][0]["gap_upper_bound"], 1)
        self.assertGreater(r["c"]["intersections"], 0)
        self.assertEqual(r["d"]["delta"], [0, 0, -0.25])
        self.assertEqual(diag.scan(w)["isolated"], ["Air"])

    def test_partial_and_selection(self):
        for i in range(4):
            box("Shell" + str(i), (0.1 * i, 0, 0.12 * i))
        box("Outside", (7, 0, 0))
        w = World(C)
        a = diag.scan(w, max_pairs=1)
        self.assertFalse(a["complete"])
        self.assertEqual(a["isolated"], [])
        b = diag.scan(w, max_pairs=1, focus=["Outside"])
        self.assertTrue(b["complete"])
        self.assertEqual(b["isolated"], ["Outside"])

    def test_inconclusive_clearance(self):
        # Planes are separated, but the AABBs overlap on all axes.
        a = np.array([[0.0, 0, 0], [1.0, 1, 0], [0.0, 1, 1]])
        b = a + np.array([0.2, -0.2, 0.2])
        mesh("A", a, [(0, 1, 2)])
        mesh("B", b, [(0, 1, 2)])
        w = World(C)
        for kind in ["touch", "apart"]:
            r = diag.evaluate(w, [dict(id="e", kind=kind, a="A", b="B", tolerance=0.01)])
            self.assertEqual(r["e"]["status"], "uncertain")

    def test_geometry_health_and_self_overlap(self):
        mesh(
            "Fold",
            [(-1, 0, 0), (1, 0, 0), (0, 0, 1), (0, -1, 0.25), (0, 1, 0.25), (0, 0.25, -1)],
            [(0, 1, 2), (3, 4, 5)],
        )
        box()
        w = World(C)
        r = diag.evaluate(
            w, [dict(id="s", kind="self", target="*"), dict(id="b", kind="self", target="Box", limit=10)]
        )
        self.assertEqual(r["s"]["intersections"], 1)
        self.assertEqual(r["s"]["details"][0]["objects"], ["Fold"])
        self.assertEqual(r["b"]["status"], "uncertain")
        self.assertEqual(diag.mesh_health(w)["boundary"], 6)

    def test_group_requirements(self):
        box("A")
        box("B", (3, 0, 0))
        box("C", (0.5, 0, 0))
        rule = dict(id="contact", a=["A", "B"], b="C", kind="touch")
        w = World(C)
        self.assertEqual(diag.evaluate(w, [rule])["contact"]["status"], "fail")
        self.assertEqual(diag.evaluate(w, [dict(rule, require="any")])["contact"]["status"], "pass")
        with self.assertRaises(ValueError):
            diag.evaluate(w, [dict(rule, b="B")])
        with self.assertRaises(ValueError):
            diag.evaluate(w, [dict(rule, limit=1)])

    def test_review_and_selectors(self):
        box("Box")
        box("Occluder", (0, -3, 0))
        p = self.block()
        p.data["review"] = [
            dict(
                id="box",
                objects="@box",
                views=["front", "back"],
                size=96,
                modes=["assembly", "isolate", "visibility", "normals", "highlight", "clay"],
            )
        ]
        r = inspect(World(C, p), self.base)
        self.assertTrue((self.base / r["parts"]["box"]["sheet"]).is_file())
        self.assertTrue((self.base / "requests.json").is_file())
        self.assertEqual(r["parts"]["box"]["notes"][0]["reason"], "low visibility")
        self.assertEqual(len(r["parts"]["box"]["views"][0]["images"]), 6)


class Forms(Case):
    def health(self, number):
        w = World(C)
        a = diag.mesh_health(w)
        self.assertEqual(a["meshes"], number)
        self.assertEqual(a["flagged"], [])
        for m in w.scene.items:
            # Positive signed volume verifies outer winding, also on descending sections.
            x, y, z = m.points[m.tris].transpose(1, 0, 2)
            self.assertGreater(float((x * np.cross(y, z)).sum()), 1e-7)
            self.assertTrue(np.isfinite(m.points).all())
            self.assertIn("astra_recipe", w.all[m.name])

    def test_taper_and_multi_branch(self):
        rows = [
            simple_path(
                "Fringe",
                kind="strand",
                axis=[1, 0, 0],
                path=[[0, 0, 2], [0.2, -0.07, 1], [0.07, 0, 0]],
                color="#4466AA",
                twist=48,
                radius=0.1,
                collection="Locks",
                branches=[
                    dict(name="Flyaway", at=0.5, path=[[-0.3, 0, 0.46], [-0.5, 0.1, 0.05]], radius=0.027)
                ],
            )
        ]
        with Changes(C) as txn:
            r = self.shapes(rows, txn)
            self.assertEqual(len(r["created"]), 2)
            self.health(2)
            self.assertEqual(Index(C).resolve("#Locks"), ["Flyaway", "Fringe"])
            xyz = World(C).surface("Fringe").points
            self.assertEqual(len(xyz), 6 * 8 + 1)
            np.testing.assert_allclose(xyz[-1], [0.07, 0, 0], atol=1e-6)
            self.assertEqual(
                bpy.data.objects["Fringe"].data.materials[0], bpy.data.objects["Flyaway"].data.materials[0]
            )
        self.assertIsNone(bpy.data.collections.get("Locks"))

    def test_closed_and_custom_profiles(self):
        ring = [[-1, 0, 0], [0, -1, 0.24], [1, 0, 0], [0, 1, 0.2]]
        section = [[-0.8, -0.7], [0, 1], [1, -0.9]]
        with Changes(C) as txn:
            self.shapes(
                [
                    simple_path("Wire", closed=True, path=ring, twist=360, steps=9),
                    simple_path("Custom", profile=section, steps=6),
                ],
                txn,
            )
            self.health(2)
            self.assertEqual(len(bpy.data.objects["Wire"].data.vertices), 4 * 9 * 8)
            self.assertEqual(len(bpy.data.objects["Custom"].data.vertices), 7 * 3)
        with self.assertRaises(ValueError), Changes(C) as txn:
            self.shapes([simple_path("Spiral", path=ring, closed=True, twist=30)], txn)

    def test_loft_and_three_folds(self):
        rows = [
            dict(
                name="Hard",
                kind="loft",
                rings=[[[i, j, z] for i, j in [(-1, -1), (1, -1), (1, 1), (-1, 1)]] for z in (0, 1)],
            )
        ]
        rows.append(
            dict(
                name="Bag",
                kind="loft",
                path=[[0, 0, 2, 0.88, 0.6], [0, 0.11, 1, 0.9, 0.58], [0, 0.14, 0, 1, 0.6]],
                profile="superellipse",
                power=0.42,
            )
        )
        for k in ("box", "soft", "knife"):
            rows.append(
                dict(
                    kind="pleat",
                    name=k,
                    path=[[0, 0, 2, 0.61], [0, 0, 1, 0.88], [0, 0, 0, 1.3]],
                    thickness=0.018,
                    steps=2,
                    pleats=dict(count=9, envelope=[0, 0.025, 0.086], profile=k),
                )
            )
        with Changes(C) as txn:
            self.shapes(rows, txn)
            self.health(5)
            w = World(C)
            self.assertFalse(np.array_equal(w.surface("knife").points, w.surface("box").points))
            self.assertFalse(np.array_equal(w.surface("soft").points, w.surface("box").points))

    def test_offset_surface_and_conform(self):
        box()
        rows = [
            dict(kind="layer", name="Shell", source="Box", offset=0.05),
            dict(
                kind="patch",
                name="Panel",
                thickness=0.02,
                grid=[[[-0.7, -0.7, 2], [0.7, -0.7, 2]], [[-0.7, 0.7, 2], [0.7, 0.7, 2]]],
                conform=dict(direction=[0, 0, -1], target="Box", offset=0.08, max_distance=1.5),
            ),
        ]
        with Changes(C) as txn:
            self.shapes(rows, txn)
            w = World(C)
            self.assertAlmostEqual(w.surface("Panel").bounds[1][2], 1.08, places=5)
            self.assertAlmostEqual(w.surface("Panel").bounds[0][2], 1.06, places=5)
            self.assertGreater(w.surface("Shell").bounds[1][2], 1.0)
            self.assertEqual(diag.mesh_health(w)["flagged"], [])
        rows[-1]["conform"]["direction"] = [0, 0, 1]
        with self.assertRaisesRegex(ValueError, "No surface"), Changes(C) as txn:
            self.shapes(rows, txn)
        self.assertEqual(World(C).names, ["Box"])

    def test_seam_pitch_and_texture(self):
        with Changes(C) as txn:
            self.shapes(
                [
                    dict(
                        name="Gold",
                        kind="seam",
                        path=[[0, 0, 0], [1, 0, 0], [2, 0, 0]],
                        pitch=0.2,
                        sides=8,
                        radius=0.014,
                        metallic=0.4,
                        grain=dict(scale=65, pattern="pebbled"),
                    )
                ],
                txn,
            )
            self.health(1)
            mesh = bpy.data.objects["Gold"].data
            self.assertEqual(len(mesh.vertices), 10 * (5 * 8 + 2))
            self.assertEqual(sum(n.type == "BUMP" for n in mesh.materials[0].node_tree.nodes), 1)
            self.assertEqual(diag.self_check(World(C), dict(kind="self", target="Gold"))["status"], "pass")

    def test_reject_nonsense_and_rollback_new_ids(self):
        initial = tuple(
            len(getattr(bpy.data, s)) for s in ("meshes", "objects", "materials", "collections")
        )
        shapes = [
            dict(radius=-1),
            dict(path=[[0, 0, 0], [0, 0, 0]]),
            dict(unknown=42),
            dict(path=[[0, 0, 1], [0, 0, 0], [0, 0, 1]]),
            dict(axis=[0, 0, 1]),
            dict(name="Hair"),
            dict(name="星" * 26),
            dict(color="ggg"),
            dict(thickness=0.1, caps=True),
            dict(kind="seam", pitch=0.000001),
            dict(sides=99999),
            dict(path=[[0, 0, 0, 0], [0, 0, 1, 0]]),
        ]
        for bad in shapes:
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError), Changes(C) as txn:
                    self.shapes([simple_path("Hair", collection="Test-rollback"), simple_path(**bad)], txn)
                self.assertEqual(
                    tuple(
                        len(getattr(bpy.data, s)) for s in ("meshes", "objects", "materials", "collections")
                    ),
                    initial,
                )

    def test_spline_recipe_in_world_space(self):
        bpy.ops.curve.primitive_bezier_curve_add(location=(4, 0, 0))
        o = C.object
        parts = [curve_recipe(o, "Lock", 0.12, "strand"), curve_recipe(o, "Trim", 0.012, "seam")]
        self.assertEqual(parts[0]["path"][-1][3], 0)
        self.assertGreater(parts[0]["path"][0][0], 2.0)
        with Changes(C) as txn:
            self.shapes(parts, txn)
            self.health(2)


class Motion(Case):
    def test_follow_translate_rigid_surface_mirror_and_field(self):
        box("Base")
        for k in ["rigid", "surface", "translate", "mirror", "field"]:
            box(k, (0.42, -1.10, 0.28), size=0.04)
        before = {k: World(C).surface(k).points.copy() for k in Index(C).names}
        item = dict(
            targets="Base",
            move=[0.25, 0.1, 0.04],
            followers=[dict(targets=k, mode=k) for k in before if k != "Base"],
        )
        with Changes(C) as txn:
            update = self.step(txn, item)
            self.assertEqual(update["steps"][0]["total"], 48)
            w = World(C)
            for k, xyz in before.items():
                old = xyz + np.array([-0.25 if k == "mirror" else 0.25, 0.1, 0.04])
                np.testing.assert_allclose(w.surface(k).points, old, atol=2e-6)
        for k, xyz in before.items():
            np.testing.assert_array_equal(World(C).surface(k).points, xyz)

    def test_rigid_rotation_and_surface_offset(self):
        box("Panel")
        box("Pin", (0.4, -1.1, 0.2), 0.05)
        box("Sleeve", (0.35, -1.09, 0.27), 0.15)
        move = dict(
            targets="Panel",
            rotate=[0, 0, 90],
            scale=[1, 1.5, 1],
            followers=[dict(mode="rigid", targets="Pin"), dict(mode="surface", targets="Sleeve")],
        )
        w = World(C)
        expected = {}
        for k in ("Pin", "Sleeve"):
            a = w.surface(k).points
            expected[k] = np.column_stack([0.5 - a[:, 1], a[:, 0], a[:, 2]])
        with Changes(C) as txn:
            self.step(txn, move)
            for k in ("Pin", "Sleeve"):
                np.testing.assert_allclose(World(C).surface(k).points, expected[k], atol=1.0e-6)

    def test_detect_shape_change_even_when_the_part_still_touches(self):
        box("Leather")
        box("Brass", (0, -1.0, 0), 0.25)
        initial = signature(World(C))
        follower = dict(targets="Brass", mode="field")
        edit = dict(targets="Leather", scale=[1.5, 1, 1], rotate=[0, 0, 30], followers=[follower])
        with Changes(C) as txn:
            row = self.step(txn, edit)["steps"][0]["objects"][-1]
            self.assertAlmostEqual(row["follower"]["shape_error"]["maximum"], 0.0625, places=5)
            touch = dict(id="seat", kind="touch", a="Brass", b="Leather")
            self.assertEqual(diag.evaluate(World(C), [touch])["seat"]["status"], "pass")
        follower["max_shape_error"] = 0.00001
        with self.assertRaisesRegex(ValueError, "shape error"), Changes(C) as txn:
            self.step(txn, dict(targets="Brass", move=[0.02, 0, 0]), edit)
        self.assertEqual(initial, signature(World(C)))
        follower["mode"] = "rigid"
        with Changes(C) as txn:
            row = self.step(txn, edit)["steps"][0]["objects"][-1]
            self.assertLess(row["follower"]["shape_error"]["maximum"], 1e-6)
        self.assertEqual(initial, signature(World(C)))

    def test_rigid_fit_rotation_planar_reflection_and_scaling(self):
        x = np.asarray([[1.0, 2, 3], [-1, 1, 2], [1, 0, 0], [0, 0, 1], [1, 4, 1]])
        y = np.column_stack([-x[:, 1], x[:, 0], x[:, 2]]) + [2.0, 4.0, 6.0]
        self.assertLess(rigid_residual(x, y)["maximum"], 1e-12)
        self.assertGreater(rigid_residual(x, y * [-1, 1, 1])["maximum"], 0.01)
        self.assertGreater(rigid_residual(x, y * 0.9)["rms"], 0.01)
        self.assertLess(rigid_residual(x[:3], y[:3])["maximum"], 1e-12)
        self.assertIsNone(rigid_residual(x[:1], y[:1])["fraction_of_diagonal"])

    def test_multiple_drivers_and_graph(self):
        for i, k in enumerate(["Pin", "Bow", "Coat"]):
            box(k, (0, i * 2.5, 0))
        links = [
            dict(source="Bow", targets="Pin", mode="translate", strength=0.5),
            dict(source="Coat", targets="Bow", mode="translate"),
        ]
        before = signature(World(C))
        with Changes(C) as txn:
            self.step(txn, dict(targets="Coat", move=[0.12, 0, 0]), project=Project(dict(links=links)))
            self.assertAlmostEqual(World(C).surface("Pin").bounds.mean(0)[0], 0.06, places=5)
        for extra in [[dict(source="Pin", targets="Coat")], [dict(source="Coat", targets="Pin")]]:
            with self.assertRaisesRegex(ValueError, "Cyclic or duplicate"), Changes(C) as txn:
                self.step(
                    txn, dict(targets="Coat", move=[0.12, 0, 0]), project=Project(dict(links=links + extra))
                )
        self.assertEqual(before, signature(World(C)))

    def test_too_far_and_partial_failure(self):
        box("A")
        box("B", (5, 0, 0))
        before = signature(World(C))
        with self.assertRaisesRegex(ValueError, "too far"), Changes(C) as txn:
            self.step(
                txn,
                dict(targets="A", move=[0, 0, 1]),
                dict(targets="A", move=[2, 0, 0], followers=[dict(targets="B", max_distance=0.03)]),
            )
        self.assertEqual(before, signature(World(C)))
        with self.assertRaises(ValueError), Changes(C) as txn:
            self.shapes([simple_path("New", collection="Temporary")], txn)
            self.step(txn, dict(targets="B", move=[0.2, 1, 0]), dict(targets="Unknown", move=[1, 0, 0]))
        self.assertEqual(before, signature(World(C)))
        self.assertNotIn("Temporary", bpy.data.collections)

    def test_shared_mesh_restore_even_after_both_changed(self):
        a = box("A")
        b = a.copy()
        b.name = "B"
        C.scene.collection.objects.link(b)
        a.scale = (0.35, 2, 1.1)
        a.rotation_euler[2] = 0.65
        C.view_layer.update()
        self.assertEqual(a.data, b.data)
        before = signature(World(C))
        original = local_vertices(a.data)
        count = len(bpy.data.meshes)
        with Changes(C) as txn:
            self.step(txn, dict(targets="A", move=[0.1, 0.2, 0.3]), dict(targets="B", move=[0.5, 0.6, 0.7]))
            self.assertNotEqual(a.data, b.data)
        self.assertEqual(signature(World(C)), before)
        np.testing.assert_array_equal(original, local_vertices(a.data))
        self.assertEqual(a.data, b.data)
        self.assertEqual(len(bpy.data.meshes), count)

    def test_regions_and_alignment(self):
        box("Left", (-2, 0, 1))
        box("Right", (1, 0, 0))
        with Changes(C) as txn:
            self.step(txn, dict(targets="Left", align_to="Right", axes="x"))
            xyz = World(C).surface("Left").bounds.mean(0)
            np.testing.assert_allclose(xyz, [1, 0, 1])
        for region in (
            dict(center=[-1, 1, 0], radius=[0.6, 0.6, 1.5]),
            dict(bounds=[[-1, 1, 0], [-1, 1, 0]], feather=0.25),
        ):
            with Changes(C) as txn:
                r = self.step(txn, dict(targets="Left", move=[0.5, 0, 0], region=region))
                self.assertEqual(r["steps"][0]["total"], 1)
        with self.assertRaisesRegex(ValueError, "No driver"), Changes(C) as txn:
            self.step(
                txn, dict(targets="Left", move=[1, 1, 0], region=dict(center=[42, 42, 42], radius=0.01))
            )

    def test_reject_shape_keys_and_modified_objects(self):
        a = box("A")
        a.shape_key_add(name="Basis")
        b = box("B")
        b.modifiers.new("Smooth", "SUBSURF")
        for name in "AB":
            with self.assertRaises(ValueError), Changes(C) as txn:
                self.step(txn, dict(targets=name, move=[1, 0, 0]))

    def test_pixel_edit_with_follower(self):
        box("Panel")
        box("Pin", (0, 0.6, 0), 0.1)
        view = self.base / "views"
        observe(C, view, views=["front"], size=128)
        step = dict(
            pick=dict(source="views", view="front", at=[64, 64], mode="object", expect="Panel"),
            tool="move",
            params=dict(delta=[0.12, 0, 0]),
            followers=[dict(targets="Pin", mode="rigid")],
        )
        with Changes(C) as txn:
            self.step(txn, step)
            self.assertAlmostEqual(World(C).surface("Pin").bounds.mean(0)[0], 0.12, places=5)


class References(Case):
    def test_conflicting_isolation_options_across_planners(self):
        box()
        p = self.block()
        p.data["coverage"] = dict(allow_isolation=False)
        for mode in (None, World(C, p)):
            for depth in (None, "image"):
                with self.assertRaisesRegex(ValueError, "allow_isolation"):
                    analyze(p, mode, depth_from=depth)
        p.parts["box"]["isolate"] = False
        for mode in (None, World(C, p)):
            for depth in (None, "image"):
                (proposal,) = analyze(p, mode, depth_from=depth)["reference_requests"]
                self.assertEqual(proposal["kind"], "view")

    def test_only_measurable_images_contribute_marker_conflicts(self):
        p = self.block()
        p.refs[0]["landmarks"] = [dict(label="clasp", pixel=[64, 48])]
        ref = sample_ref(
            self.reply,
            id="sheet",
            trust="generated",
            view="right",
            landmarks=[dict(label="clasp", pixel=[64, 80])],
        )
        p.refs.append(ref)
        for update in (
            {},
            dict(status="accepted"),
            dict(camera_confirmed=True),
            dict(purpose="structure"),
            dict(purpose="measurement", camera_confirmed=False),
            dict(status="pending", camera_confirmed=True),
        ):
            ref.update(update)
            self.assertFalse(library.consistency(p)["conflicts"])
        ref.update(status="accepted")
        self.assertEqual(library.consistency(p)["conflicts"][0]["type"], "marker")

    def test_pending_reply_cannot_block_a_correct_original(self):
        first = library.register(
            Project(),
            self.base / "first",
            self.reply,
            name="proposal",
            origin="generated",
            metadata=dict(features=dict(loops=1)),
        )
        second = library.register(
            Project.load(first["project"]),
            self.base / "second",
            self.source,
            name="drawing",
            metadata=dict(features=dict(loops=2)),
        )
        self.assertEqual(second["valid"], ["drawing"])
        self.assertEqual(second["pending"], ["proposal"])
        self.assertEqual(second["conflicts"][0]["reference"], "proposal")
        with self.assertRaisesRegex(ValueError, "contradicts"):
            library.decide(Project.load(second["project"]), self.base / "bad", "proposal", True)
        self.assertFalse((self.base / "bad").exists())

    def test_decision_requires_real_confirmation_flag(self):
        p, *_ = self.pending()
        for flag in ("false", "true", 0, 1, None):
            with self.assertRaisesRegex(ValueError, "confirm_camera"):
                library.decide(
                    p,
                    self.base / "bad",
                    "answer",
                    True,
                    confirm_camera=flag,
                    metadata=dict(purpose="measurement"),
                )
        self.assertFalse((self.base / "bad").exists())

    def start(self):
        # An asymmetric object removes the sampling tie between back and right.
        box().scale.y = 0.45
        p = self.block()
        queue = self.base / "queue"
        queue.mkdir()
        data = analyze(p, World(C, p), out=queue, samples=1900)
        item = data["reference_requests"][0]
        self.assertEqual(item["kind"], "isolated")
        self.assertEqual(item["view"], "back")
        self.assertTrue((queue / item["guide"]).is_file())
        self.assertIn("部品", item["suggested_prompt"])
        self.assertIn("単体", item["suggested_prompt"])
        self.assertEqual(data["inputs"]["image"], str(self.source))
        return p, data, item, queue / "requests.json"

    def pending(self):
        p, before, item, path = self.start()
        r = library.register(
            p, self.base / "pending", self.reply, name="answer", request=item["id"], queue=path
        )
        self.assertEqual(r["pending"], ["answer"])
        self.assertEqual(r["valid"], ["image"])
        self.assertEqual(len(p.refs), 1)
        q = Project.load(r["project"])
        self.assertEqual(q.refs[-1]["trust"], "generated")
        self.assertEqual(q.refs[-1]["purpose"], "structure")
        return q, before, item, path

    def test_preflight_for_manual_and_missing_part(self):
        p = self.block()
        r = analyze(p)
        self.assertEqual(r["coverage"]["box"]["mode"], "preflight")
        self.assertEqual(r["reference_requests"][0]["view"], "back")
        p.data["language"] = "en"
        p.parts["box"]["request"] = dict(
            kind="detail", view=dict(yaw=-42, pitch=-15), reason="hidden joint"
        )
        p.parts["box"]["optional"] = True
        box("Other")
        w = World(C, p)
        r = analyze(p, w)
        self.assertIn("close-up", r["reference_requests"][0]["suggested_prompt"])
        self.assertIn("hidden joint", r["reference_requests"][0]["suggested_prompt"])
        self.assertEqual(r["reference_requests"][0]["pitch"], -15)
        self.assertEqual(analyze(p, w, limit=0)["reference_requests"], [])
        with self.assertRaises(ValueError):
            analyze(p, w, only=["missing"])

    def test_depth_prefers_lateral_and_preserves_default(self):
        p = self.block()
        expected = analyze(p)
        self.assertEqual(expected["reference_requests"][0]["view"], "back")
        p.data["coverage"] = dict(depth_from="image")
        box().scale.y = 0.33
        for world in (None, World(C, p)):
            res = analyze(p, world)
            proposed = res["reference_requests"][0]
            self.assertEqual((proposed["kind"], proposed["view"]), ("isolated", "right"))
            self.assertEqual(proposed["depth_from"], "image")
            self.assertIn("奥行き", proposed["suggested_prompt"])
            stat = res["coverage"]["box"]["depth"]
            self.assertEqual((stat["status"], stat["angle_degrees"]), ("suggested", 90))
        del p.data["coverage"]
        self.assertEqual(expected, analyze(p))

    def test_depth_off_axis_and_nearly_parallel_guards(self):
        p = self.block()
        p.refs[0]["view"] = dict(yaw=25, pitch=12)
        p.parts["box"]["views"] = [dict(yaw=-155, pitch=-12), dict(yaw=24), dict(yaw=36)]
        a = analyze(p, depth_from="image")
        self.assertFalse(a["reference_requests"])
        self.assertEqual(a["coverage"]["box"]["depth"]["status"], "no_complementary_view")
        p.parts["box"]["views"].extend([dict(yaw=68), dict(yaw=115)])
        b = analyze(p, depth_from="image")
        self.assertEqual(b["reference_requests"][0]["view"], dict(yaw=115))
        p.parts["box"]["request"] = dict(kind="construction", view="back", reason="loop count")
        r = analyze(p, depth_from="image")["reference_requests"][0]
        self.assertEqual(r["view"], "back")
        self.assertNotIn("depth_from", r)

    def test_depth_scope_and_visibility_gates(self):
        p = self.block()
        p.refs.append(sample_ref(self.reply, id="side", view="left"))
        self.assertFalse(analyze(p, depth_from="image")["reference_requests"])
        self.assertEqual(
            analyze(p, depth_from="image")["coverage"]["box"]["depth"]["status"], "primary_view_available"
        )
        p.refs[1].update(trust="generated", status="accepted", camera_confirmed=True)
        r = analyze(p, depth_from="image")
        self.assertEqual(r["coverage"]["box"]["depth"]["status"], "supplementary_view_available")
        for source in ("side", "unknown"):
            with self.assertRaisesRegex(ValueError, "approved"):
                analyze(p, depth_from=source)
        p.refs[1]["camera_confirmed"] = False
        self.assertTrue(analyze(p, depth_from="image")["reference_requests"])
        box()
        p.refs[0]["center"] = [20, 0, 0]
        missed = analyze(p, World(C, p), depth_from="image")
        self.assertFalse(missed["reference_requests"])
        self.assertEqual(missed["coverage"]["box"]["depth"]["status"], "source_not_visible")
        p.data["parts"]["second"] = "Box"
        p = Project(p.data)
        p.refs[0]["scope"] = ["second"]
        self.assertEqual(
            analyze(p, only=["box"], depth_from="image")["coverage"]["box"]["depth"]["status"],
            "outside_scope",
        )

    def test_depth_uses_visible_side_and_handles_fully_blocked(self):
        p = self.block()
        p.parts["box"].update(isolate=False, views=["right", "left"])
        p.data["coverage"] = dict(allow_isolation=False)
        box()
        box("Blocker", at=(3, 0, 0), size=2.4)
        r = analyze(p, World(C, p), depth_from="image", samples=1000)
        self.assertEqual(r["reference_requests"][0]["view"], "left")
        box("Opposite", at=(-3, 0, 0), size=2.4)
        r = analyze(p, World(C, p), depth_from="image", samples=1000)
        self.assertFalse(r["reference_requests"])
        self.assertEqual(r["coverage"]["box"]["depth"]["status"], "no_complementary_view")
        p.data["coverage"]["allow_isolation"] = True
        r = analyze(p, World(C, p), depth_from="image", samples=1000)
        self.assertEqual(r["reference_requests"][0]["kind"], "isolated")

    def test_depth_requests_survive_pack_reply_and_retry(self):
        p = self.block()
        p.data["language"] = "en"
        box()
        queue = self.base / "depth"
        queue.mkdir()
        data = analyze(p, World(C, p), out=queue, depth_from="image")
        item = data["reference_requests"][0]
        manifest = queue / "requests.json"
        brief = library.pack(p, self.base / "brief", manifest, item["id"])
        with zipfile.ZipFile(brief["archive"]) as z:
            self.assertIn(b"Clarify depth", z.read("prompt.txt"))
        reg = library.register(
            p, self.base / "answer", self.reply, name="side", queue=manifest, request=item["id"]
        )
        q = Project.load(reg["project"])
        self.assertEqual(q.data["requests"][0]["depth_from"], "image")
        self.assertFalse(analyze(q, depth_from="image")["reference_requests"])
        refusal = library.decide(q, self.base / "refused", "side", False, notes="Left-right swap")
        q = Project.load(refusal["project"])
        req = retry(q, "side")["reference_requests"][0]
        self.assertEqual(req["depth_from"], "image")
        self.assertIn("Clarify depth", req["suggested_prompt"])
        del item["depth_from"]
        dump(manifest, data)
        with self.assertRaisesRegex(ValueError, "parameters"):
            library.pack(p, self.base / "tampered", manifest, item["id"])

    def test_deterministic_pending_confirm_and_primary_score(self):
        p, before, item, path = self.pending()
        repeat = analyze(self.block(), World(C, self.block()), samples=1900)
        self.assertEqual(before["coverage"], repeat["coverage"])
        pending = analyze(p, World(C, p), samples=1900)
        self.assertEqual(before["coverage"]["box"]["coverage"], pending["coverage"]["box"]["coverage"])
        self.assertFalse(pending["reference_requests"])
        self.assertEqual(set(align(World(C, p))), {"image"})
        rec = library.decide(p, self.base / "ok", "answer", True, confirm_camera=True, notes="Reviewed")
        q = Project.load(rec["project"])
        r = analyze(q, World(C, q), samples=1900)
        a = before["coverage"]["box"]
        b = r["coverage"]["box"]
        self.assertAlmostEqual(a["primary_coverage"], b["primary_coverage"])
        self.assertGreater(b["coverage"], a["coverage"])
        self.assertEqual(set(align(World(C, q))), {"image"})
        rec = library.decide(
            p,
            self.base / "allow",
            "answer",
            True,
            confirm_camera=True,
            metadata=dict(purpose="measurement"),
        )
        q = Project.load(rec["project"])
        self.assertEqual(set(align(World(C, q))), {"image", "answer"})
        for req in r["reference_requests"]:
            self.assertEqual([x["id"] for x in req["sources"]], ["image"])

    def test_wrong_direction_and_rejection(self):
        p, before, item, path = self.pending()
        with self.assertRaisesRegex(ValueError, "Confirm"):
            library.decide(p, self.base / "err", "answer", True, metadata=dict(purpose="measurement"))
        self.assertFalse((self.base / "err").exists())
        r = library.decide(p, self.base / "unconfirmed", "answer", True)
        q = Project.load(r["project"])
        self.assertEqual(
            analyze(q, World(C, q), samples=1900)["coverage"]["box"]["coverage"],
            before["coverage"]["box"]["coverage"],
        )
        r = library.decide(p, self.base / "no", "answer", False, notes="Wrong view")
        q = Project.load(r["project"])
        self.assertEqual(r["rejected"], ["answer"])
        after = analyze(q, World(C, q), samples=1900)
        self.assertFalse(any(r["id"] == item["id"] for r in after["reference_requests"]))
        self.assertEqual(after["coverage"]["box"]["coverage"], before["coverage"]["box"]["coverage"])

    def test_explicit_retry_with_feedback_and_history(self):
        pending, _, first, _ = self.pending()
        with self.assertRaisesRegex(ValueError, "pending"):
            retry(pending, "answer")
        accepted = library.decide(pending, self.base / "ok", "answer", True, confirm_camera=True)
        with self.assertRaisesRegex(ValueError, "confirmed"):
            retry(Project.load(accepted["project"]), "answer", feedback="Another")
        note = "側面が出た。背面から金具を描く。"
        r = library.decide(pending, self.base / "no", "answer", False, notes=note)
        p = Project.load(r["project"])
        folder = self.base / "retry"
        folder.mkdir()
        q = retry(p, "answer", world=World(C, p), out=folder)
        (item,) = q["reference_requests"]
        self.assertTrue((folder / item["guide"]).is_file())
        self.assertIn(note, item["suggested_prompt"])
        self.assertEqual(item["retry_of"], first["id"])
        self.assertNotEqual(item["id"], first["id"])
        self.assertEqual([s["id"] for s in item["sources"]], ["image"])
        self.assertEqual(item["view"], first["view"])
        correction = self.base / "corrected.png"
        source = self.rgb.copy()
        source[16:28, 46:60] = 0
        png(correction, source)
        r = library.register(
            p,
            self.base / "corrected",
            correction,
            request=item["id"],
            queue=folder / "requests.json",
            name="back",
        )
        self.assertEqual(r["pending"], ["back"])
        self.assertEqual(r["rejected"], ["answer"])
        corrected = Project.load(r["project"])
        self.assertEqual(corrected.data["requests"][-1]["retry_of"], first["id"])
        r = library.decide(corrected, self.base / "usable", "back", True, confirm_camera=True)
        with self.assertRaisesRegex(ValueError, "already exists"):
            retry(Project.load(r["project"]), "answer")

    def test_retry_wrong_angle_and_tamper(self):
        p, _, _, _ = self.pending()
        r = library.decide(p, self.base / "other", "answer", True, confirm_camera=True, view="right")
        q = Project.load(r["project"])
        with self.assertRaisesRegex(ValueError, "correction"):
            retry(q, "answer")
        folder = self.base / "new"
        folder.mkdir()
        queue = retry(q, "answer", feedback="rear", out=folder)
        item = queue["reference_requests"][0]
        self.assertEqual(item["view"], "back")
        item["feedback"] = "a changed request"
        dump(folder / "requests.json", queue)
        with self.assertRaisesRegex(ValueError, "parameters"):
            library.register(
                q, self.base / "no", self.source, request=item["id"], queue=folder / "requests.json"
            )

    def test_batch_not_replayed_for_different_subject(self):
        p, _, _, path = self.pending()
        p.data["subject"] = "Other subject"
        with self.assertRaisesRegex(ValueError, "Stale request"):
            library.register(p, self.base / "no", self.reply, request="ref-unchosen", queue=path)

    def test_portable_single_brief_with_deduplicated_original(self):
        p = self.block()
        p.refs.append(sample_ref(self.source, id="side", view="right"))
        q = self.base / "queue"
        q.mkdir()
        box().scale.y = 0.45
        data = analyze(p, World(C, p), out=q, samples=1900)
        item = data["reference_requests"][0]
        info = library.pack(p, self.base / "pack", q / "requests.json", item["id"])
        self.assertEqual(info["original_files"], 1)
        with zipfile.ZipFile(info["archive"]) as z:
            self.assertEqual(
                set(z.namelist()),
                {"brief.json", "prompt.txt", "originals/01.png", "camera.png", "README.txt"},
            )
            self.assertNotIn(str(self.base).encode(), z.read("brief.json"))
            self.assertEqual(z.read("originals/01.png"), self.source.read_bytes())
            self.assertEqual(z.read("camera.png"), (q / item["guide"]).read_bytes())
            self.assertIn(item["id"].encode(), z.read("brief.json"))
        (q / item["guide"]).write_bytes(self.source.read_bytes())
        with self.assertRaisesRegex(ValueError, "guide"):
            library.pack(p, self.base / "bad", q / "requests.json", item["id"])
        self.assertFalse((self.base / "bad").exists())

    def test_brief_never_uses_generated_asset_or_another_guide(self):
        p, _, _, _ = self.pending()
        p = Project.load(library.decide(p, self.base / "ok", "answer", False, notes="wrong")["project"])
        q = self.base / "queue2"
        q.mkdir()
        data = retry(p, "answer", out=q)
        item = data["reference_requests"][0]
        info = library.pack(p, self.base / "pack", q / "requests.json", item["id"])
        with zipfile.ZipFile(info["archive"]) as z:
            self.assertEqual(info["original_files"], 1)
            self.assertNotIn("camera.png", z.namelist())
            self.assertFalse(any(self.reply.read_bytes() in z.read(n) for n in z.namelist()))
        item["guide"] = "../絵 1.png"
        dump(q / "requests.json", data)
        with self.assertRaisesRegex(ValueError, "guide"):
            library.pack(p, self.base / "bad", q / "requests.json", item["id"])
        self.assertFalse((self.base / "bad").exists())

    def test_conflict_gates(self):
        p = self.block()
        p.data["features"] = {"clasps": 1}
        r = library.register(
            p,
            self.base / "pending",
            self.reply,
            name="button",
            origin="generated",
            metadata=dict(features=dict(clasps=2)),
        )
        self.assertEqual(r["conflicts"][0]["expected"], 1)
        q = Project.load(r["project"])
        with self.assertRaisesRegex(ValueError, "contradicts"):
            library.decide(q, self.base / "blocked", "button", True, confirm_camera=True)
        self.assertFalse((self.base / "blocked").exists())
        rec = library.decide(q, self.base / "rejected", "button", False)
        self.assertFalse(rec["conflicts"])
        p.refs[0]["landmarks"] = [dict(label="lock", point=[0, 0, 0], pixel=[64, 48])]
        p.refs.append(
            sample_ref(
                self.reply,
                id="side",
                view="right",
                landmarks=[dict(label="lock", point=[0, 0, 0], pixel=[64, 80])],
            )
        )
        self.assertEqual(library.consistency(p)["conflicts"][0]["type"], "marker")

    def test_sheet_mixed_rows_and_single(self):
        rgb = np.full((200, 320, 3), 255, np.uint8)
        rgb[8:92, 12:308] = 44
        rgb[108:192, 12:148] = 72
        rgb[108:192, 172:308] = 9
        png(self.reply, rgb)
        seal = digest(self.reply)
        report = library.regions(self.reply, self.base / "regions")
        boxes = [[0, 0, 320, 100], [0, 100, 160, 100], [160, 100, 160, 100]]
        self.assertEqual(report["suggested_crops"], boxes)
        self.assertEqual([read(self.base / "regions" / k)["crop"] for k in report["metadata"]], boxes)
        self.assertEqual(report["dimensions"], [320, 200])
        self.assertEqual(seal, digest(self.reply))
        self.assertEqual(library.panel_hints(self.source), [])
        with self.assertRaisesRegex(ValueError, "another image"):
            check_source(type("Test", (), dict(region_sha=seal))(), self.source)

    def test_drag_region_axes_reverse_and_bounds(self):
        self.assertEqual(region_from_points((0.5, 0.625), (0.25, 0.125), (320, 160)), [80, 60, 80, 80])
        self.assertEqual(region_from_points((-0.10, 1.1), (0.75, 0), (320, 160)), [0, 0, 240, 160])
        self.assertEqual(region_from_points((0.75, 0), (-0.10, 1.1), (320, 160)), [0, 0, 240, 160])

    def test_panel_hints_and_shared_file(self):
        rgb = np.full((140, 360, 3), 255, np.uint8)
        for t in [0, 120, 240]:
            rgb[10:130, t + 16 : t + 104] = 16
        png(self.reply, rgb)
        p, _, __, ___ = self.pending()
        hints = library.consistency(p)["warnings"]
        self.assertEqual(len(next(w for w in hints if "suggested_crops" in w)["suggested_crops"]), 3)
        args = dict(name="new", view="right", metadata=dict(crop=[120, 0, 120, 140]))
        rec = library.panel(p, self.base / "next", "answer", **args)
        self.assertEqual(rec["pending"], ["answer", "new"])
        q = Project.load(rec["project"])
        self.assertEqual(q.asset(q.refs[-2]), q.asset(q.refs[-1]))
        self.assertEqual(q.refs[-1]["sources"], ["answer"])
        self.assertFalse(q.refs[-1]["camera_confirmed"])
        with self.assertRaises(ValueError):
            library.panel(q, self.base / "bad", "answer", **args)
        with self.assertRaises(ValueError):
            library.panel(q, self.base / "bad", "image", **args)

    def test_snapshots_hash_and_duplicates(self):
        p, _, item, path = self.pending()
        q = p.asset(p.refs[-1])
        self.assertNotEqual(q, self.reply)
        self.assertEqual(digest(self.reply), digest(q))
        with self.assertRaisesRegex(ValueError, "already"):
            library.register(p, self.base / "duplicate", self.reply, request=item["id"], queue=path)
        with self.assertRaisesRegex(ValueError, "already"):
            library.register(p, self.base / "other", self.reply, name="same", origin="generated")
        q.write_bytes(self.source.read_bytes())
        with self.assertRaisesRegex(ValueError, "changed"):
            library.consistency(p)
        self.assertNotEqual(digest(self.reply), digest(q))

    def test_stale_and_tampered_request_rejected(self):
        p, data, item, path = self.start()
        data["reference_requests"][0]["view"] = "front"
        dump(path, data)
        with self.assertRaisesRegex(ValueError, "parameters"):
            library.register(p, self.base / "answer", self.reply, request=item["id"], queue=path)
        p.data["subject"] = "A completely different scene"
        with self.assertRaisesRegex(ValueError, "Stale request"):
            library.register(p, self.base / "answer", self.reply, request=item["id"], queue=path)


class Variants(Case):
    def setup_scene(self):
        box()
        p = self.block()
        p.data["checks"] = [dict(id="front", kind="visible", target="Box", size=96)]
        config = dict(
            views=["front", "right"],
            size=96,
            align=["image"],
            variants=[
                dict(id="dx", steps=[dict(targets="Box", move=[0.22, 0, 0])]),
                dict(id="dy", steps=[dict(targets="Box", move=[0, 0.48, 0])]),
                dict(id="pipe", shapes=[simple_path("Pipe", color="E8A856", collection="Extras")]),
            ],
        )
        self.dest = self.base / "preview"
        return p, config

    def test_preview_no_side_effects_and_replay(self):
        p, cfg = self.setup_scene()
        before = signature(World(C))
        state = preview(C, p, cfg, self.base, self.dest)
        self.assertEqual(before, signature(World(C)))
        self.assertEqual(Index(C).names, ["Box"])
        self.assertNotIn("Extras", bpy.data.collections)
        self.assertEqual(len(state["candidates"]), 4)
        self.assertTrue((self.dest / "variants.png").exists())
        records = state["candidates"]
        self.assertLess(records[1]["references"]["image"]["iou"], 1.0)
        self.assertEqual(records[2]["references"]["image"]["iou"], 1.0)
        self.assertEqual(records[2]["references"]["image"]["calibration"]["method"], "locked")
        for item in records:
            with Changes(C) as txn:
                c = choose(C, self.dest, item["id"], txn)
                self.assertEqual(c["after"], item["signature"])
            self.assertEqual(before, signature(World(C)))
        with Changes(C) as txn:
            choose(C, self.dest, "dy", txn)
            txn.commit()
        np.testing.assert_allclose(World(C).surface("Box").bounds.mean(0), [0, 0.48, 0], atol=1e-6)
        with self.assertRaisesRegex(ValueError, "Stale variants"), Changes(C) as txn:
            choose(C, self.dest, "dx", txn)

    def test_replay_digest_guards(self):
        p, cfg = self.setup_scene()
        state = preview(C, p, cfg, self.base, self.dest)
        before = signature(World(C))
        record = state["candidates"][1]
        record["recipe"]["steps"][0]["move"] = [0.6, 0, 0]
        dump(self.dest / "variants.json", state)
        with self.assertRaisesRegex(ValueError, "Modified"), Changes(C) as txn:
            choose(C, self.dest, "dx", txn)
        del state["fingerprint"]
        state["fingerprint"] = fingerprint(state)
        dump(self.dest / "variants.json", state)
        with self.assertRaisesRegex(ValueError, "differs"), Changes(C) as txn:
            choose(C, self.dest, "dx", txn)
        self.assertEqual(before, signature(World(C)))

    def test_bad_branch_rolls_back_all(self):
        p, cfg = self.setup_scene()
        cfg["variants"][-1]["steps"] = [dict(targets="missing", move=[1, 0, 0])]
        before = signature(World(C))
        with self.assertRaises(ValueError):
            preview(C, p, cfg, self.base, self.dest)
        self.assertFalse(self.dest.exists())
        self.assertEqual(signature(World(C)), before)
        self.assertNotIn("Pipe", bpy.data.objects)

    def test_out_of_frame_is_flagged(self):
        p, cfg = self.setup_scene()
        cfg["variants"] = [dict(id="bad", steps=[dict(targets="Box", move=[20, 20, 0])])]
        state = preview(C, p, cfg, self.base, self.dest)
        self.assertTrue(state["candidates"][1]["warnings"])

    def test_frame_focus_follows_each_detail_and_warns_for_actual_clipping(self):
        p, _ = self.setup_scene()
        box("Hem", at=(0, 0, -5))
        front = dict(view="front", center=[0, 0, 0], scale=35, width=96, height=96, distance=12)
        hem = dict(front, focus="Hem", center=[0, 0, -5])
        cfg = dict(
            focus="@box",
            frames=[front, hem],
            variants=[dict(id="wide", steps=[dict(targets="Hem", move=[1, 0, 0])])],
        )
        state = preview(C, p, cfg, self.base, self.dest)
        self.assertFalse(state["candidates"][0]["warnings"])
        self.assertEqual([w["view"] for w in state["candidates"][1]["warnings"]], [2])
        self.assertEqual(state["frames"][1]["focus"], "Hem")
        with Changes(C) as txn:
            result = choose(C, self.dest, "wide", txn)
            self.assertEqual(result["after"], state["candidates"][1]["signature"])

    def test_frame_context_overrides_whole_sheet(self):
        p, _ = self.setup_scene()
        box("Rivet", at=(0, -1.5, 0), size=0.5)
        frame = dict(view="front", center=[0, 0, 0], scale=38, width=96, height=96, distance=12)
        cfg = dict(
            focus="Rivet",
            context=False,
            frames=[frame, dict(frame, context=True), dict(frame, context=False)],
            variants=[dict(id="tilt", steps=[dict(targets="Rivet", move=[0.2, 0, 0])])],
        )
        state = preview(C, p, cfg, self.base, self.dest)
        for item in state["candidates"]:
            solo, scene, again = [digest(self.dest / f) for f in item["images"]]
            self.assertEqual(solo, again)
            self.assertNotEqual(solo, scene)
            self.assertFalse(item["warnings"])

    def test_bad_detail_settings_do_not_leave_outputs(self):
        p, _ = self.setup_scene()
        before = signature(World(C))
        frame = dict(view="front", center=[0, 0, 0], scale=36, width=96, height=96, distance=12)
        for extra in ({"focus": "missing"}, {"fucos": "@box"}, {"context": "false"}, {"height": 120}):
            cfg = dict(frames=[dict(frame, **extra)], variants=[dict(id="still", steps=[])])
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                preview(C, p, cfg, self.base, self.dest)
            self.assertFalse(self.dest.exists())
            self.assertEqual(signature(World(C)), before)

    def test_shared_mesh_edit_and_color_failure(self):
        p, cfg = self.setup_scene()
        a = bpy.data.objects["Box"]
        b = a.copy()
        C.scene.collection.objects.link(b)
        b.location.x = 3
        m = bpy.data.materials.new("Gold")
        a.data.materials.append(m)
        preview(C, p, cfg, self.base, self.dest)
        self.assertEqual(a.data, b.data)
        m.diffuse_color = (0.94, 0.31, 0.04, 1)
        with self.assertRaisesRegex(ValueError, "Stale variants"), Changes(C) as txn:
            choose(C, self.dest, "dx", txn)


if __name__ == "__main__":
    print("BLENDER", bpy.app.version_string, "ASTRA", astra_modeler.__file__)
    astra_modeler.register()
    try:
        result = unittest.TextTestRunner(verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
        )
        if not result.wasSuccessful():
            raise AssertionError("Astra 0.2 integration failures")
    finally:
        astra_modeler.unregister()
