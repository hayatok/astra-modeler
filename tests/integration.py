"""Blender-only tests. Run with --background --factory-startup --python-exit-code 1."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import astra_modeler
from astra_modeler.edit import apply, pick
from astra_modeler.observe import compare, manifest, observe, raster
from astra_modeler.scene import VIEWS, Snapshot, local_vertices, ray, transform

c = bpy.context


def cube(name="Box", loc=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(location=loc)
    c.object.name = name
    return c.object


def grid():
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=24, y_subdivisions=24, size=2)
    obj = c.object
    for v in obj.data.vertices:
        d = v.co.length / 0.4
        v.co.z = 0.1 * max(0, 1 - d * d) ** 2
    obj.data.update()
    return obj


class MeshTests(unittest.TestCase):
    def setUp(self):
        if c.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        bpy.ops.object.select_all(action="SELECT")
        bpy.ops.object.delete(use_global=False)
        self.tmp = tempfile.TemporaryDirectory(dir=ROOT / "work")
        self.root = Path(self.tmp.name)
        self.src = self.root / "before"
        self.out = self.root / "change"

    def tearDown(self):
        self.tmp.cleanup()

    def capture(self, **kw):
        return observe(c, self.src, size=96, **kw)

    def center(self, view="front", mode="face", **kw):
        return pick(c, self.src, view, [48, 48], mode=mode, **kw)

    def test_capture_identity(self):
        a = cube()
        selected = list(c.selected_objects)
        scene = (c.scene.camera, c.scene.render.engine, c.scene.render.resolution_x)
        info = self.capture()
        self.assertEqual(scene, (c.scene.camera, c.scene.render.engine, c.scene.render.resolution_x))
        self.assertEqual(selected, list(c.selected_objects))
        self.assertEqual(c.object, a)
        for view in info["frames"]:
            for layer in ("", ".parts", ".mask", ".normals"):
                self.assertEqual(
                    (self.src / (view + layer + ".png")).read_bytes()[:8], b"\x89PNG\r\n\x1a\n"
                )
        self.assertTrue((self.src / "sheet.png").exists())
        result = compare(self.src, self.src, self.out)
        for rep in result["views"].values():
            self.assertEqual(rep["silhouette_iou"], 1.0)
            self.assertFalse(rep["changed_surface_pixels"])
        with self.assertRaises(FileExistsError):
            self.capture()

    def test_every_angle_hits_corresponding_pixel(self):
        a = cube()
        a.location = (4.0, -2.0, -0.5)
        a.rotation_euler = (0.25, 0.4, -0.08)
        a.scale = (0.9, 1.35, 0.6)
        snap = Snapshot(c)
        for f in snap.frames(list(VIEWS), 71).values():
            _, _, tri, depth = raster(snap, f)
            for y in range(0, 71, 4):
                for x in range(0, 71, 4):
                    loc, _, idx, d = snap.tree.ray_cast(*ray(f, x, y))
                    if loc is None:
                        self.assertEqual(tri[y, x], -1)
                    else:
                        self.assertEqual(tri[y, x], idx)
                        self.assertAlmostEqual(depth[y, x], d, 5)

    def test_frontmost_and_guard(self):
        cube("Back", (0, 2, 0))
        cube("Near", (0, -2, 0))
        self.capture(views=["front", "back"])
        self.assertEqual(self.center().part.obj.name, "Near")
        self.assertEqual(self.center("back").part.obj.name, "Back")
        with self.assertRaisesRegex(ValueError, "Expected"):
            self.center(expect="Back")
        for pt in ((-1, 0), (0, 96), (48, 0.5), (0, 0)):
            with self.assertRaises(ValueError):
                pick(c, self.src, "front", pt, mode="face")
        with self.assertRaisesRegex(ValueError, "Increase radius"):
            self.center(mode="brush", radius=1e-5)

    def test_rig_and_stale_protection(self):
        cube()
        self.capture()
        sel = self.center()
        sel.preview(self.root / "pick")
        self.assertTrue((self.root / "pick" / "selection.png").exists())
        with np.load(self.root / "pick" / "vertices.npz") as verts:
            np.testing.assert_array_equal(verts["indices"], sel.indices)
        result = apply(c, sel, "move", output=self.out, delta=[0, -0.3, 0])
        self.assertEqual(result["moved"], 4)
        self.assertEqual(manifest(self.src)["frames"], manifest(self.out / "after")["frames"])
        with self.assertRaisesRegex(ValueError, "Stale"):
            self.center()
        with self.assertRaisesRegex(ValueError, "Stale"):
            apply(c, sel, "move", delta=[1, 0, 0])
        observe(c, self.root / "other", size=96)
        with self.assertRaisesRegex(ValueError, "Mismatched"):
            compare(self.src, self.root / "other", self.root / "fail")
        self.assertFalse((self.root / "fail").exists())

    def test_cage_and_projection(self):
        a = cube()
        sub = a.modifiers.new("Rounded", "SUBSURF")
        sub.levels = 2
        info = self.capture()
        self.assertFalse(info["objects"][0]["exact"])
        with self.assertRaisesRegex(ValueError, "Topology"):
            self.center()
        with self.assertRaisesRegex(ValueError, "exceeds"):
            self.center(max_projection=0.0001)
        s = self.center(max_projection=0.5)
        self.assertTrue(s.report()["projected"])
        self.assertGreater(s.projection, 0.01)
        self.src = self.root / "cage"
        self.capture(geometry="base")
        self.assertEqual(len(self.center().indices), 4)

    def test_deformation_transfer(self):
        a = grid()
        mod = a.modifiers.new("Offset", "DISPLACE")
        mod.direction = "Z"
        mod.strength = 4.0
        mod.mid_level = 0.0
        self.capture(views=["top"])
        s = self.center(view="top", mode="brush", radius=0.28)
        self.assertAlmostEqual(s.surface[2] - s.point[2], 4.0, places=4)
        self.assertTrue(len(s.indices) > 4)

    def test_unrelated_island(self):
        near = cube("Pair", (0, -1.01, 0))
        cube("Other", (0, 1.01, 0))
        bpy.ops.object.select_all(action="SELECT")
        c.view_layer.objects.active = near
        bpy.ops.object.join()
        self.capture()
        s = self.center(mode="island")
        self.assertEqual(len(s.indices), 8)
        wide = self.center(mode="brush", radius=6.0)
        np.testing.assert_array_equal(wide.indices, s.indices)
        self.assertEqual(len(self.center(mode="object").indices), 16)
        volume = self.center(mode="volume", radius=6.0)
        self.assertTrue(volume.report()["through_walls"])
        self.assertEqual(len(volume.indices), 16)

    def test_world_delta_shared_data(self):
        a = cube()
        a.scale = (-1.4, 0.7, 1.2)
        a.rotation_euler = (0.3, -0.5, 0.2)
        other = a.copy()
        c.collection.objects.link(other)
        other.location = (5, 0, 0)
        self.capture(objects=[a.name])
        s = self.center()
        coords = local_vertices(a.data)
        before = transform(coords, a.matrix_world)
        result = apply(c, s, "move", delta=(0.04, 0.13, -0.12))
        self.assertTrue(result["made_single_user"])
        self.assertNotEqual(a.data, other.data)
        np.testing.assert_array_equal(coords, local_vertices(other.data))
        outside = s.weights == 0
        np.testing.assert_array_equal(coords[outside], local_vertices(a.data)[outside])
        delta = transform(local_vertices(a.data), a.matrix_world) - before
        np.testing.assert_allclose(delta[s.indices], np.tile([0.04, 0.13, -0.12], (4, 1)), atol=2e-6)

    def test_shape_keys_blocked(self):
        a = cube()
        a.shape_key_add(name="Basis")
        self.capture()
        with self.assertRaisesRegex(ValueError, "shape-key"):
            apply(c, self.center(), "move", delta=(0.0, 0.0, 1.0))

    def test_rollback(self):
        a = cube()
        self.capture()
        before = local_vertices(a.data)
        s = self.center()
        with mock.patch("astra_modeler.edit.write_comparison", side_effect=OSError("injected")):
            with self.assertRaisesRegex(OSError, "injected"):
                apply(c, s, "move", output=self.out, delta=(0.5, 0, 0))
        np.testing.assert_array_equal(before, local_vertices(a.data))
        self.assertFalse(self.out.exists())
        self.assertEqual(self.center().face, s.face)

    def test_flatten(self):
        a = grid()
        self.capture(views=["top"])
        s = self.center("top", "brush", radius=0.5, hardness=1.0)
        apply(c, s, "flatten", pivot=(0, 0, 0), plane_normal=(0, 0, 1), strength=1.0)
        np.testing.assert_allclose(local_vertices(a.data)[:, 2], 0.0, atol=1e-6)

    def test_smooth_and_fair(self):
        a = grid()
        for op in ["smooth", "fair"]:
            self.src = self.root / op
            self.capture(views=["top"])
            s = self.center("top", "brush", radius=0.68, hardness=1.0)
            before = local_vertices(a.data)
            apply(c, s, op, strength=1.0, iterations=4)
            after = local_vertices(a.data)
            np.testing.assert_array_equal(before[s.weights == 0], after[s.weights == 0])
            self.assertLess(after[:, 2].max(), before[:, 2].max())
        self.assertLess(abs(after[:, 2]).max(), 0.001)

    def test_scale_and_inflate(self):
        a = cube()
        self.capture()
        s = self.center(mode="object")
        apply(c, s, "scale", factors=(1.0, 0.5, 1.5))
        np.testing.assert_allclose(a.dimensions, (2, 1, 3), atol=1.0e-6)
        self.src = self.root / "scaled"
        self.capture()
        apply(c, self.center(mode="object"), "inflate", amount=0.2)
        self.assertGreater(a.dimensions.z, 3.0)

    def test_operator_transfer(self):
        import bmesh

        a = cube()
        s = c.scene.astra
        s.folder = str(self.root)
        s.size = 96
        s.mode = "face"
        self.assertEqual(bpy.ops.astra.capture(), {"FINISHED"})
        self.assertEqual(bpy.ops.astra.pick(), {"FINISHED"})
        self.assertEqual(bpy.ops.astra.transfer(), {"FINISHED"})
        bm = bmesh.from_edit_mesh(a.data)
        self.assertEqual(len([v for v in bm.verts if v.select]), 4)
        bpy.ops.object.mode_set(mode="OBJECT")

    def test_operator_edit(self):
        cube()
        s = c.scene.astra
        s.folder = str(self.root)
        s.size = 96
        s.mode = "face"
        self.assertEqual(bpy.ops.astra.capture(), {"FINISHED"})
        self.assertEqual(bpy.ops.astra.pick(), {"FINISHED"})
        self.assertEqual(bpy.ops.astra.apply(), {"FINISHED"})
        self.assertEqual(bpy.ops.astra.compare(), {"FINISHED"})
        self.assertTrue(Path(s.last, "comparison.png").exists())


if __name__ == "__main__":
    (ROOT / "work").mkdir(exist_ok=True)
    astra_modeler.register()
    try:
        result = unittest.TextTestRunner(verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromTestCase(MeshTests)
        )
        if not result.wasSuccessful():
            raise RuntimeError("Astra test failures")
    finally:
        astra_modeler.unregister()
