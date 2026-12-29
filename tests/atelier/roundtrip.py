# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify native reload, hair edit, geometry, skin, expressions and animation through Blender's glTF importer."""

import json
import struct
import sys
import tempfile
from pathlib import Path

import bpy
import numpy as np
from mathutils.kdtree import KDTree

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from astra_modeler.atelier import audit, game, guides, pick, pose, stage
from astra_modeler.atelier.face import EXPRESSIONS
from astra_modeler.atelier.hair import Layout
from astra_modeler.atelier.settings import resolve
from astra_modeler.scene import local_vertices, transform
from astra_modeler.spec import read


def native(path):
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True) == {"FINISHED"}
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {"FINISHED"}


def points(ctx, objects):
    ctx.view_layer.update()
    deps = ctx.evaluated_depsgraph_get()

    def world(o):
        ev = o.evaluated_get(deps)
        return transform(local_vertices(ev.data), ev.matrix_world)

    return np.vstack([world(o) for o in objects])


def distance(x, y):
    tree = KDTree(len(y))
    for i, p in enumerate(y):
        tree.insert(p, i)
    tree.balance()
    return max(tree.find(p)[2] for p in x)


def check_glb(path, report):
    raw = path.read_bytes()
    magic, version, size, chunk, kind = struct.unpack_from("<4sIIII", raw)
    assert (magic, version, size, kind) == (b"glTF", 2, len(raw), 0x4E4F534A)
    gltf = json.loads(raw[20 : 20 + chunk])
    assert len(gltf["meshes"]) == len(gltf["skins"]) == len(gltf["animations"]) == 1
    helpers = gltf["skins"][0]["extras"]["astraHalfRotation"]
    assert len(helpers) == 4 and helpers["Forearm.R"] == "ElbowArc.R"
    animated = {gltf["nodes"][c["target"]["node"]]["name"] for c in gltf["animations"][0]["channels"]}
    assert {helpers[k] for k in animated if k in helpers} <= animated
    mesh = gltf["meshes"][0]
    assert len(mesh["primitives"]) == 1
    assert set(mesh["extras"]["targetNames"]) == set(report["targets"]) == set(EXPRESSIONS)
    data = mesh["primitives"][0]
    attributes = {"POSITION", "NORMAL", "COLOR_0", "JOINTS_0", "WEIGHTS_0"}
    assert "uri" not in gltf["buffers"][0]
    assert len(gltf.get("images", [])) == report["textures"]
    if report["textures"]:
        assert report["textures"] == 1
        attributes.add("TEXCOORD_0")
        image = gltf["images"][0]
        assert image["mimeType"] == "image/png" and "uri" not in image
        storage = gltf["bufferViews"][image["bufferView"]]
        offset = storage["byteOffset"] + 28 + chunk
        assert raw[offset : offset + 8] == b"\x89PNG\r\n\x1a\n"
        assert gltf["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"] == {"index": 0}
    assert set(data["attributes"]) == attributes
    assert gltf["animations"][0]["name"] == "Wave"
    assert report["joints"] == len(gltf["skins"][0]["joints"])
    assert sum(count for _, _, count in mesh["extras"]["astraRanges"]) == report["vertices"]


def imported(path, report, states):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ctx = bpy.context
    scene = ctx.scene
    scene.render.fps = 100
    scene.render.fps_base = 1.0
    assert bpy.ops.import_scene.gltf(filepath=str(path), merge_vertices=False) == {"FINISHED"}
    # Some importer versions create a small Icosphere as a bone display object.
    (mesh,) = [o for o in scene.objects if o.type == "MESH" and o.find_armature()]
    (arm,) = [o for o in scene.objects if o.type == "ARMATURE"]
    assert len(arm.data.bones) == report["joints"]
    assert len(mesh.data.polygons) == report["triangles"]
    assert len(mesh.data.vertices) == report["vertices"]
    assert len(mesh.data.color_attributes) > 0
    assert len(mesh.data.uv_layers) == report["textures"]
    if report["textures"]:
        nodes = mesh.data.materials[0].node_tree.nodes
        textures = [n.image for n in nodes if n.type == "TEX_IMAGE"]
        assert textures and all(tuple(im.size) == (1024, 1024) for im in textures)
    assert expressions(mesh) == set(EXPRESSIONS)
    keys = mesh.data.shape_keys.key_blocks
    assert bpy.data.actions and mesh.find_armature() == arm
    error = {}
    first = None
    for frame, expected in states.items():
        scene.frame_set(frame)
        output = points(ctx, [mesh])
        assert np.isfinite(output).all()
        if frame == 0:
            first = output.copy()
        if frame == 246:
            assert keys["Joy"].value > 0.78 and keys["Blink"].value > 0.15
            assert np.linalg.norm(output - first, axis=1).max() > 0.21
        # Allow for vertex reordering on import. Compare all actual vertices
        # in both directions rather than just bounds, bones or a thumbnail.
        d = max(distance(expected, output), distance(output, expected))
        error[frame] = d
        print("GLB FRAME", frame, len(output), "maximum nearest error (metres)", d, flush=True)
        assert d < 0.00008, error
    scene.frame_set(271)
    assert keys["Blink"].value > 0.995
    scene.frame_set(320)
    assert keys["Blink"].value < 0.001 and keys["Joy"].value < 0.001
    assert np.max(np.abs(points(ctx, [mesh]) - first)) < 0.00008
    return error


def expressions(mesh):
    return {k.name for k in list(mesh.data.shape_keys.key_blocks)[1:]}


def verify_paint(info, parts):
    """Open each eye independently. Keep the viewport tint and the
    material's high-definition pupil separate, including after reload."""
    from astra_modeler.atelier import accents, fibres, iris
    from astra_modeler.scene import array

    if not info["settings"]["finish"]["accents"]:
        assert accents.texture(parts) == (None, {})
        return
    images = []
    for key, row in iris.CHARTS.items():
        obj = parts[key]
        mesh = obj.data
        layer = mesh.uv_layers[accents.LAYER]
        uv = array(layer.data, "uv", 2)
        uv[:, 1] = 1 - uv[:, 1]
        pixels = uv * accents.SIZE - [iris.COLUMN, row]
        assert np.max(abs(pixels)) < 94
        assert np.all(pixels.max(axis=0) > 30) and np.all(pixels.min(axis=0) < -30)
        preview = mesh.color_attributes.active_color
        assert preview.name == "Astra.preview" and np.ptp(array(preview.data, "color", 4)[:, :3]) > 0.005
        assert mesh.color_attributes["Astra.tint"].domain == "POINT"
        mat = mesh.materials[0].node_tree
        img = mat.nodes[accents.NAME].image
        assert img.packed_file and img.size[0] == accents.SIZE
        images.append(img)
    assert images[0] == images[1]
    pixels = np.empty(accents.SIZE**2 * 4, dtype=np.float32)
    images[0].pixels.foreach_get(pixels)
    tex = pixels.reshape(accents.SIZE, accents.SIZE, 4)[::-1, :, :3]
    for row in iris.CHARTS.values():
        # The pupil itself and the lower halo are a meaningful distance apart.
        centre = tex[row, iris.COLUMN]
        crescent = tex[row + 62, iris.COLUMN]
        assert np.linalg.norm(centre - crescent) > 0.15
    encoded, gain = accents.texture(parts)
    assert set(iris.CHARTS) <= gain.keys()
    assert encoded.startswith(b"\x89PNG")
    painted = [k for k in gain if k.startswith("Hair.")]
    if info["settings"]["hair"]["rhythm"]:
        assert painted
    for k in painted:
        piece = parts[k].data
        physical, uv, _ = accents.seams(piece)
        assert len(physical) == len(piece.vertices)
        xy = uv * accents.SIZE - [fibres.COLUMN, fibres.ROW]
        assert xy.min() > 1
        assert xy[:, 0].max() < fibres.TILE_WIDTH * fibres.N
        assert xy[:, 1].max() < fibres.TILE_HEIGHT
    assert len({parts[k].data.materials[0] for k in painted}) <= 1


def compare(folder, ctx, report=None):
    scene = ctx.scene
    arm, parts = audit.members(scene)
    verify_paint(audit.read_stage(scene), parts)
    if report is None:
        report = game.export(scene, folder / "model.glb", motion=True)
    check_glb(folder / "model.glb", report)
    states = {}
    with audit.surfaces_only(ctx, parts):
        for frame, amount, blink in ((0, 0, 0), (105, 1, 0), (129, 1, 0), (246, 0.93, 0.18)):
            pose.set_pose(arm, "wave", amount)
            if frame in (105, 129):
                # Independent expectations at the positive and negative swing extrema.
                swing = 8 if frame == 105 else -12
                for key, deg in (("Hand.R", 0.56 * swing), ("Forearm.R", 0.97 * swing)):
                    bone = arm.pose.bones[key]
                    bone.rotation_quaternion = bone.rotation_quaternion @ pose.orient(bone, (0, deg, 0))
            pose.expression(arm, {"Joy": 0.86 * amount, "Blink": blink})
            states[frame] = points(ctx, [o for k, o in sorted(parts.items()) if not o.hide_render])
    return imported(folder / "model.glb", report, states)


def test(folder):
    ctx = bpy.context
    cfg = resolve(read(ROOT / "examples" / "atelier" / "sora.json"))
    draw = guides.make(ctx, cfg)
    assert guides.read(draw) == cfg
    obj = next(o for o in draw.objects if o.get(guides.KEY) == "WeaveL0")
    obj.data.splines[0].bezier_points[10].co.y += 0.004
    ctx.view_layer.update()
    native(folder / "毛束.blend")
    edited = guides.read(ctx.scene)
    assert set(edited["locks"]) == {"WeaveL0"}
    assert Layout(cfg).description()["plan_id"] != Layout(edited).description()["plan_id"]
    live, info = stage.make(ctx, edited)
    arm, parts = audit.members(live)
    assert "PlaitR.02" in arm.data.bones and "PlaitL.02" in arm.data.bones
    assert audit.inspect(ctx)["passed"]
    half = arm.pose.bones["ElbowArc.R"].constraints["Astra • Half bend"]
    half.mute = True
    assert "joint_rig" in audit.inspect(ctx, poses=False)["errors"]
    try:
        game.export(live, folder / "broken.glb", motion=True)
    except ValueError as err:
        assert "ElbowArc.R" in str(err)
    else:
        raise AssertionError("Ignored a disabled elbow constraint")
    half.mute = False
    ctx.view_layer.update()
    state = pick.capture(live)
    native(folder / "新規.blend")
    assert pick.capture(ctx.scene) == state
    assert audit.read_stage(ctx.scene)["settings"] == edited
    assert audit.inspect(ctx)["passed"]
    print("ATELIER NATIVE RELOAD PASS", flush=True)
    return compare(folder, ctx)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    if args:
        for path in map(Path, args):
            bpy.ops.wm.open_mainfile(
                filepath=str((path / "model.blend").resolve()), load_ui=False, use_scripts=False
            )
            state = pick.capture(bpy.context.scene)
            assert state["capture_id"] == read(path / "handoff.json")["pin_input"]["capture_id"]
            report = read(path / "export.json")
            label = audit.read_stage(bpy.context.scene)["name"]
            errors = compare(path, bpy.context, report)
            print("ASSET", label, json.dumps(errors), flush=True)
    else:
        with tempfile.TemporaryDirectory() as temp:
            test(Path(temp))
    print("ATELIER ROUNDTRIP PASS", bpy.app.version_string)
