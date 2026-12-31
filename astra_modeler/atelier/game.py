# SPDX-License-Identifier: GPL-3.0-or-later
"""A narrow glTF 2.0 writer for Atelier's rig + vertex paint + relative shape keys.

One skinned primitive. Retain positions at bind, not evaluated ink shells.
The exporter never changes the active scene, selection, frame or pose.
"""

import json
import struct

import numpy as np
from mathutils import Matrix, Quaternion

from ..scene import array, local_vertices, transform
from . import accents, joints, paint
from .audit import bindings, members, read_stage, registered_issues
from .geometry import unit
from .pose import angles_for, orient

# Rotate every frame (joints, geometry and bind matrices) to +Y up.
AXIS = Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, -1, 0, 0), (0, 0, 0, 1)))
DTYPES = {5126: "<f4", 5125: "<u4", 5123: "<u2", 5121: "u1"}


class Glb:
    def __init__(self):
        self.blob = bytearray()
        self.doc = {
            "asset": {"version": "2.0", "generator": "Astra Modeler / Atelier"},
            "accessors": [],
            "bufferViews": [],
            "nodes": [],
            "scene": 0,
        }

    def view(self, data, target=None):
        view = {"buffer": 0, "byteOffset": len(self.blob), "byteLength": data.nbytes}
        if target:
            view["target"] = target
        self.blob.extend(data.tobytes())
        self.blob.extend(bytes(-len(self.blob) % 4))
        self.doc["bufferViews"].append(view)
        return len(self.doc["bufferViews"]) - 1

    def put(self, data, component=5126, *, target=None, bounds=False, sparse=False):
        data = np.asarray(data, dtype=DTYPES[component]).reshape(len(data), -1)
        if not np.isfinite(data).all():
            raise ValueError("Nonfinite values in glTF buffer")
        kind = {1: "SCALAR", 2: "VEC2", 3: "VEC3", 4: "VEC4", 16: "MAT4"}[data.shape[1]]
        record = dict(componentType=component, type=kind, count=len(data))
        if bounds:
            record.update(min=data.min(0).tolist(), max=data.max(0).tolist())
        if sparse:
            idx = np.flatnonzero(data.any(axis=1))
            if idx.size:
                itype = 5123 if idx[-1] < 65536 else 5125
                record["sparse"] = dict(
                    count=len(idx),
                    indices=dict(componentType=itype, bufferView=self.view(idx.astype(DTYPES[itype]))),
                    values=dict(bufferView=self.view(data[idx])),
                )
        else:
            record["bufferView"] = self.view(data, target)
        refs = self.doc["accessors"]
        refs.append(record)
        return len(refs) - 1

    def save(self, path):
        self.doc["buffers"] = [dict(byteLength=len(self.blob))]
        j = json.dumps(self.doc, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
        j += b" " * (-len(j) % 4)
        size = 28 + len(j) + len(self.blob)
        with path.open("xb") as stream:
            stream.write(struct.pack("<4sIIII", b"glTF", 2, size, len(j), 0x4E4F534A))
            stream.write(j)
            stream.write(struct.pack("<II", len(self.blob), 0x004E4942))
            stream.write(self.blob)
        return size


def rotation(q):
    q = q.normalized()
    return [q.x, q.y, q.z, q.w]


def skeleton(asset, arm):
    bones = arm.data.bones
    num = {b.name: i for i, b in enumerate(bones)}
    matrices = []
    roots = []
    for b in bones:
        mat = AXIS @ arm.matrix_world @ b.matrix_local @ AXIS.transposed()
        matrices.append(np.asarray(mat.inverted()).T.copy())
        if b.parent:
            mat = AXIS @ b.parent.matrix_local.inverted() @ b.matrix_local @ AXIS.transposed()
        else:
            roots.append(num[b.name])
        translation, quaternion, scale = mat.decompose()
        node = dict(name=b.name, translation=list(translation), rotation=rotation(quaternion))
        if not np.allclose(scale[:], np.ones(3), atol=2.0e-6):
            node["scale"] = list(scale)
        if b.children:
            node["children"] = [num[c.name] for c in b.children]
        asset.doc["nodes"].append(node)
    if len(roots) != 1:
        raise ValueError("Use an armature with one root")
    asset.doc["skins"] = [
        dict(
            name=arm.name,
            joints=list(num.values()),
            skeleton=roots[0],
            inverseBindMatrices=asset.put(matrices),
        )
    ]
    asset.doc["skins"][0]["extras"] = {"astraHalfRotation": joints.drivers(arm)}
    return roots[0], num


def influences(obj, num, arm):
    indices = {
        g.index: num[g.name]
        for g in obj.vertex_groups
        if g.name in num and arm.data.bones[g.name].use_deform
    }
    joints = np.zeros((len(obj.data.vertices), 4), dtype=np.uint16)
    weights = np.zeros(joints.shape, dtype=np.float32)
    for v in obj.data.vertices:
        i = 0
        for g in v.groups:
            if g.group in indices and g.weight > 0:
                joints[v.index, i] = indices[g.group]
                weights[v.index, i] = g.weight
                i += 1
    return joints, weights / weights.sum(1)[:, None]


def geometry(asset, arm, parts, num, info, shading, split_morphs=False):
    chunks = {k: [] for k in ("POSITION", "NORMAL", "COLOR_0", "JOINTS_0", "WEIGHTS_0")}
    texture, gains = accents.texture(parts)
    if texture:
        chunks["TEXCOORD_0"] = []
    faces = []
    changes = {}
    signed = set()
    reserved = set(info["rig"].get("expressions", {}))
    offsets = []
    n = 0
    for k, obj in sorted(parts.items()):
        mesh = obj.data
        if any(
            m.show_render
            and not (m.type == "ARMATURE" or (m.type == "SOLIDIFY" and m.name == "Atelier • Line"))
            for m in obj.modifiers
        ):
            raise ValueError(f"{k}: apply additional modifiers on a copy before game export")
        if not mesh.polygons:
            raise ValueError(k + ": cannot export empty geometry")
        attr = mesh.color_attributes.get("Astra.tint")
        if not attr or attr.domain != "POINT":
            raise ValueError(k + ": expected vertex colour layer Astra.tint")
        tint = array(attr.data, "color", 4)[:, :3]
        world = obj.matrix_world
        if world.to_3x3().determinant() <= 0.0:
            raise ValueError(k + ": apply reflected scales before export")
        points = local_vertices(mesh)
        norm = unit(paint.vertex_normals(mesh) @ np.linalg.inv(np.array(world)[:3, :3]))
        if (np.linalg.norm(norm, axis=1) < 0.995).any():
            raise ValueError(k + ": invalid normals, recalculate before export")
        if shading == "cel":
            tint = paint.flatten(
                obj["astra_role"], k == "Face.Head" or ".Eye.Lid" in k, tint, norm, info["settings"]
            )
        if k in gains:
            vertices, coords, triangles = accents.seams(mesh)
            chunks["TEXCOORD_0"].append(coords)
            tint = tint[vertices] * gains[k]
            points, norm = points[vertices], norm[vertices]
        else:
            vertices = slice(None)
            triangles = array(mesh.loop_triangles, "vertices", 3, np.int32)
            if texture:
                chunks["TEXCOORD_0"].append(np.broadcast_to(accents.WHITE, (len(points), 2)))
        mat = AXIS @ world
        chunks["POSITION"].append(transform(points, mat))
        chunks["NORMAL"].append(norm @ np.asarray(AXIS.to_3x3()).T)
        chunks["COLOR_0"].append(np.clip(tint, 0.0, 1.0))
        joints, weights = influences(obj, num, arm)
        chunks["JOINTS_0"].append(joints[vertices])
        chunks["WEIGHTS_0"].append(weights[vertices])
        faces.append(n + triangles)
        if mesh.shape_keys:
            keys = mesh.shape_keys
            if not keys.use_relative:
                raise ValueError(k + ": convert absolute shape keys to relative")
            for shape in list(keys.key_blocks)[1:]:
                if split_morphs:
                    from .dressing import CLOTH

                    if not k.startswith(CLOTH):
                        reserved.add(shape.name)
                    elif shape.slider_min < 0:
                        signed.add(shape.name)
                delta = array(shape.data, "co", 3) - array(shape.relative_key.data, "co", 3)
                changes.setdefault(shape.name, []).append((n, delta[vertices] @ np.array(mat.to_3x3()).T))
        offsets.append([k, n, len(points)])
        n += len(points)
    attrs = {}
    for key, data in chunks.items():
        component = (5123 if len(num) > 256 else 5121) if key == "JOINTS_0" else 5126
        attrs[key] = asset.put(np.concatenate(data), component, target=34962, bounds=key == "POSITION")
    triangles = np.concatenate(faces)
    ids = asset.put(triangles.ravel(), 5123 if n <= 65535 else 5125, target=34963)
    primitive = dict(attributes=attrs, indices=ids, material=0)
    mesh = dict(name=info["name"], primitives=[primitive], extras={"astraRanges": offsets})
    if "extensions" in info:
        mesh["extras"]["astraExtensions"] = info["extensions"]
    if signed:
        if signed & reserved:
            raise ValueError(
                "Separate face and garment channels before splitting: "
                + ", ".join(sorted(signed & reserved))
            )
        expanded = {}
        pairs = {}
        for label, entries in changes.items():
            if label not in signed:
                expanded[label] = entries
                continue
            positive, negative = label + ".Pos", label + ".Neg"
            if positive in changes or negative in changes or len(positive.encode("utf-8")) > 63:
                raise ValueError("Use a shorter unique morph name before splitting: " + label)
            expanded[positive] = entries
            expanded[negative] = [(start, -delta) for start, delta in entries]
            pairs[label] = dict(positive=positive, negative=negative)
        changes = expanded
        mesh["extras"]["astraSignedMorphs"] = pairs
    if changes:
        primitive["targets"] = []
        for parts in changes.values():
            delta = np.zeros((n, 3), dtype=np.float32)
            for start, moves in parts:
                delta[start : start + len(moves)] = moves
            primitive["targets"].append({"POSITION": asset.put(delta, bounds=True, sparse=True)})
        mesh["weights"] = [0.0] * len(changes)
        mesh["extras"]["targetNames"] = list(changes)
    asset.doc["meshes"] = [mesh]
    material = {
        "name": "Atelier / " + shading,
        "pbrMetallicRoughness": {"metallicFactor": 0.0, "roughnessFactor": 0.78},
    }
    if shading == "cel":
        asset.doc["extensionsUsed"] = ["KHR_materials_unlit"]
        material["extensions"] = {"KHR_materials_unlit": {}}
    if texture:
        storage = asset.view(np.frombuffer(texture, np.uint8))
        asset.doc["images"] = [dict(name=accents.NAME, bufferView=storage, mimeType="image/png")]
        asset.doc["samplers"] = [dict(magFilter=9729, minFilter=9987, wrapS=33071, wrapT=33071)]
        asset.doc["textures"] = [dict(source=0, sampler=0)]
        material["pbrMetallicRoughness"]["baseColorTexture"] = {"index": 0}
    asset.doc["materials"] = [material]
    return n, len(triangles), list(changes)


def sample_clip(asset, arm, num, mesh_node, targets):
    # A short test action for reviewing joint weights in engines with linear
    # blend skinning. The Blender file keeps its existing actions and pose.
    times = [0.0, 0.19, 0.4, 0.62, 0.84, 1.05, 1.29, 1.52, 1.76, 2.0, 2.22, 2.46, 2.71, 2.95, 3.2]
    levels = [0.0, 0.045, 0.31, 0.76, 0.99, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 0.93, 0.56, 0.12, 0.0]
    wave = [0.0, 0.0, 0.0, 0.0, -4.0, 8.0, -12.0, 10.0, -10.0, 8.0, -6.0, 0.0, 0.0, 0.0, 0.0]
    blink = [0.0, 0.0, 0.94, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.18, 1.0, 0.0, 0.0]
    timeline = asset.put(times, bounds=True)
    samplers = []
    channels = []

    def send(node, path, data):
        channels.append(dict(sampler=len(samplers), target=dict(node=node, path=path)))
        samplers.append(dict(input=timeline, output=asset.put(data), interpolation="LINEAR"))

    helpers = asset.doc["skins"][0].get("extras", {}).get("astraHalfRotation", {})
    for name, angles in angles_for("wave").items():
        if name not in num:
            continue
        b = arm.pose.bones[name]
        bind = b.bone.matrix_local.to_quaternion()
        if b.parent:
            bind = b.parent.bone.matrix_local.to_quaternion().inverted() @ bind
        rot = orient(b, angles)
        track = []
        corrections = []
        previous = None
        axis = AXIS.to_quaternion()
        for level, swing in zip(levels, wave):
            q = Quaternion().slerp(rot, level)
            if name in ("Hand.R", "Forearm.R"):
                q = q @ orient(b, (0, swing * (0.56 if name == "Hand.R" else 0.97), 0))
            if name in helpers:
                half = axis @ bind @ Quaternion().slerp(q, 0.5) @ axis.inverted()
                corrections.append(rotation(half))
            value = axis @ bind @ q @ axis.inverted()
            if previous and value.dot(previous) < 0:
                value.negate()
            previous = value
            track.append(rotation(value))
        send(num[name], "rotation", track)
        if corrections:
            send(num[helpers[name]], "rotation", corrections)
    if targets:
        values = np.zeros((len(times), len(targets)))
        for label, weights in (("Blink", blink), ("Joy", np.asarray(levels) * 0.86)):
            if label in targets:
                values[:, targets.index(label)] = weights
        send(mesh_node, "weights", values.ravel())
    asset.doc["animations"] = [dict(name="Wave", samplers=samplers, channels=channels)]


def export(scene, path, *, shading="cel", motion=False, split_morphs=False):
    if type(split_morphs) is not bool:
        raise ValueError("split_morphs must be boolean")
    if shading not in ("cel", "pigment"):
        raise ValueError("Choose cel or pigment shading")
    info = read_stage(scene)
    arm, parts = members(scene)
    if arm.mode == "EDIT" or any(o.mode == "EDIT" for o in parts.values()):
        raise ValueError("Leave Edit Mode before exporting")
    rig = bindings(arm, parts)
    if rig["unsupported_bends"]:
        raise ValueError(
            "Restore the half-bend constraint and rest frame on " + ", ".join(rig["unsupported_bends"])
        )
    if rig["invalid_weights"] or rig["missing_armature"] or rig["missing_bones"]:
        raise ValueError("Run the Atelier audit and repair skinning before exporting")
    visible = {k: o for k, o in parts.items() if not o.hide_render}
    if not visible:
        raise ValueError("No visible Atelier geometry")
    issues = registered_issues(arm, visible, info)
    if issues:
        raise ValueError("Repair registered targets: " + ", ".join(issues))
    asset = Glb()
    root, num = skeleton(asset, arm)
    vertices, triangles, labels = geometry(asset, arm, visible, num, info, shading, split_morphs)
    if "extensions" in info:
        meta = info["extensions"]
        absent = sorted(set(meta["garments"]) - visible.keys()) + sorted(
            set(meta["expressions"]) - set(labels)
        )
        if absent:
            raise ValueError("Missing registered export targets: " + ", ".join(absent))
    node = len(num)
    asset.doc["nodes"].append(dict(name=info["name"], mesh=0, skin=0))
    asset.doc["scenes"] = [dict(name=info["name"], nodes=[root, node])]
    if motion:
        sample_clip(asset, arm, num, node, labels)
    size = asset.save(path)
    return dict(
        file=path.name,
        bytes=size,
        vertices=vertices,
        triangles=triangles,
        joints=len(num),
        targets=labels,
        signed_morphs=asset.doc["meshes"][0]["extras"].get("astraSignedMorphs", {}),
        extensions=info.get("extensions", {}),
        animated=motion,
        preserve_volume_unsupported=rig["preserve_volume"],
        shading=shading,
        skipped=sorted(parts.keys() - visible.keys()),
        textures=len(asset.doc.get("images", [])),
        scope="Bind pose, tagged meshes, linear skinning, vertex colors and optional local paint. No inverted contours.",
    )
