# SPDX-License-Identifier: GPL-3.0-or-later
"""Track the same elbow and knee cross-sections through real pose evaluation."""

import numpy as np

from ..scene import array, local_vertices, transform

ATTRIBUTE = "Astra.sections"
SIZES = {"Elbow.L": 32, "Elbow.R": 32, "Knee.L": 24, "Knee.R": 24}


def annotate(mesh, sections):
    data = mesh.attributes.new(name=ATTRIBUTE, type="INT", domain="POINT")
    labels = np.zeros(len(mesh.vertices), dtype=np.int32)
    for i, (key, n) in enumerate(SIZES.items()):
        labels[sections[key]] = np.arange(1, n + 1) + i * 100
    data.data.foreach_set("value", labels)


def read(mesh):
    marks = mesh.attributes.get(ATTRIBUTE)
    if not marks or marks.data_type != "INT" or marks.domain != "POINT":
        return None
    labels = array(marks.data, "value", 1, np.int32)
    order = np.argsort(labels)
    expected = np.concatenate([i * 100 + np.arange(1, n + 1) for i, n in enumerate(SIZES.values())])
    if not np.array_equal(labels[order][labels[order] != 0], expected):
        return None
    active = order[-len(expected) :]
    return dict(zip(SIZES, np.split(active, np.cumsum(list(SIZES.values()))[:-1])))


def area(ring):
    # The norm of the vector area projects onto the mean anatomical
    # section plane. This does not depend on the viewing angle or pose.
    local = ring - ring.mean(axis=0)
    return np.linalg.norm(np.sum(np.cross(local, np.roll(local, 1, 0)), axis=0)) * 0.5


def measure(base, posed, ids, live=None):
    live = ids if live is None else live
    result = {}
    for key, index in ids.items():
        original = area(base[index])
        if original <= 1.0e-12:
            continue
        result[key] = float(round(area(posed[live[key]]) / original, 6))
    return result


def inspect(obj, deps, xyz):
    mesh = obj.data
    base = read(mesh)
    live = read(obj.evaluated_get(deps).data)
    if base is None or live is None:
        return {}
    # Sort both sets separately, so a modifier that reorders vertices
    # but preserves the section labels is harmless.
    rest = transform(local_vertices(mesh), obj.matrix_world)
    return measure(rest, xyz, base, live)


DRIVERS = {
    f"{driver}.{side}": f"{helper}.{side}"
    for driver, helper in (("UpperArm", "ShoulderArc"), ("Forearm", "ElbowArc"), ("Shin", "KneeArc"))
    for side in ("L", "R")
}


def drivers(arm):
    """Reopened rigs can predate the shoulder helpers. Never add bones on file load."""
    return {
        driver: key
        for driver, key in DRIVERS.items()
        if not key.startswith("ShoulderArc.") or arm.get("astra_shoulder_arc") or key in arm.data.bones
    }


def unsupported(arm):
    missing = []
    for driver, key in drivers(arm).items():
        p = arm.pose.bones.get(key)
        parent = arm.pose.bones.get(driver)
        c = p.constraints.get("Astra • Half bend") if p else None
        if (
            not c
            or not parent
            or c.type != "COPY_TRANSFORMS"
            or c.target != arm
            or c.subtarget != driver
            or c.mute
            or c.mix_mode != "REPLACE"
            or c.owner_space != "POSE"
            or c.target_space != "POSE"
            or p.parent != parent.parent
            or not p.bone.use_deform
            or abs(c.influence - 0.5) > 1.0e-5
            or not np.allclose(p.bone.matrix_local, parent.bone.matrix_local, rtol=0, atol=1.0e-6)
        ):
            missing.append(key)
    return missing
