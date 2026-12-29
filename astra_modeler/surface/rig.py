# SPDX-License-Identifier: GPL-3.0-or-later
import bpy
import numpy as np
from mathutils import Matrix, Vector

PRECISION = 2048


def _quantize(weights):
    raw = weights * PRECISION
    q = np.rint(raw).astype(np.int32)
    # Keep the partition of unity exact after grouping identical values.
    missing = PRECISION - q.sum(1)
    q[np.arange(len(q)), np.argmax(raw, axis=1)] += missing
    if q.min() < 0 or np.any(q.sum(1) != PRECISION):
        raise ValueError("Unable to quantize normalized groups")
    return q


def _groups(obj, names, weights):
    n = len(obj.data.vertices)
    if weights is None:
        vg = obj.vertex_groups.new(name=names[0])
        vg.add(list(range(n)), 1.0, "REPLACE")
        return 1
    q = _quantize(weights)
    for name, w in zip(names, q.T):
        ids = np.flatnonzero(w)
        if not len(ids):
            continue
        order = ids[np.argsort(w[ids])]
        boundary = np.r_[0, 1 + np.flatnonzero(np.diff(w[order])), len(order)]
        group = obj.vertex_groups.new(name=name)
        for i, j in zip(boundary, boundary[1:]):
            group.add(order[i:j].tolist(), float(w[order[i]]) / PRECISION, "REPLACE")
    return int(np.max((q > 0).sum(axis=1)))


def bind(context, frame, skeleton, objects, collection):
    arm = bpy.data.armatures.new("Astra • Pose")
    obj = bpy.data.objects.new(arm.name, arm)
    collection.objects.link(obj)
    matrix = Matrix(frame.basis.tolist()).to_4x4()
    matrix.translation = Vector(frame.offset)
    obj.matrix_world = matrix
    obj.show_in_front = True
    obj["astra_rig"] = True
    arm.display_type = "STICK"
    arm.show_names = False
    groups = {c: arm.collections.new(c) for c in skeleton.groups}
    context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        for name, spec in skeleton.bones.items():
            b = arm.edit_bones.new(name)
            if b.name != name:
                raise ValueError("Bone naming conflict")
            b.head = spec["head"]
            b.tail = spec["tail"]
            if spec["parent"]:
                b.parent = arm.edit_bones[spec["parent"]]
                b.use_connect = (b.head - b.parent.tail).length < 1e-6
            if spec["axis"] is not None:
                b.align_roll(Vector(spec["axis"]))
            b.use_deform = name != "Root"
            # Do not inherit an automatically chosen collection from an earlier bone.
            for old in list(b.collections):
                old.unassign(b)
            groups[spec["group"]].assign(b)
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    for key, group in groups.items():
        group.is_visible = key in ("Body", "Arms", "Legs")
    for name, b in arm.bones.items():
        category = skeleton.bones[name]["group"]
        b.color.palette = {
            "Body": "THEME04",
            "Hair": "THEME06",
            "Accessories": "THEME09",
            "Skirt": "THEME03",
        }.get(category, "THEME01" if name.endswith(".L") else "THEME02")
    for helper, driver in skeleton.correctives.items():
        # Identical rest frames and parent. Blender blends the rotations in
        # pose space using the shorter arc, for arbitrary animator edits too.
        b = obj.pose.bones[helper]
        c = b.constraints.new("COPY_TRANSFORMS")
        c.name = "Astra • Half bend"
        c.target = obj
        c.subtarget = driver
        c.owner_space = c.target_space = "POSE"
        c.influence = 0.5
    maximum = 0
    nverts = 0
    for key, target in objects.items():
        names, weights = skeleton.assigned[key]
        maximum = max(maximum, _groups(target, names, weights))
        nverts += len(target.data.vertices)
        modifier = target.modifiers.new("Astra • Skin", "ARMATURE")
        modifier.object = obj
        modifier.use_deform_preserve_volume = True
    context.view_layer.update()
    stats = dict(
        object=obj.name,
        bones=len(arm.bones),
        groups=skeleton.groups,
        vertices=nverts,
        meshes=len(objects),
        max_influences=maximum,
        weight_step=1 / PRECISION,
    )
    return obj, stats
