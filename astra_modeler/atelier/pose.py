# SPDX-License-Identifier: GPL-3.0-or-later
"""Low A, supported contrapposto and a joint stress pose on ordinary Blender bones."""

import json
from math import radians, sqrt

import numpy as np
from mathutils import Euler, Quaternion, Vector

from ..spec import number
from .edits import ARM_POSES
from .options import EXPRESSIONS, expression_mix

POSES = {
    "stand": {},
    **{k: {} for k in ARM_POSES},
    "present": {
        "Spine": (0, -0.35, 0),
        "Chest": (2.0, -6.95, 7.0),
        "Neck": (1, 3, -5.0),
        "Head": (1, 3, -9),
        "Shoulder.L": (0, -2, 0),
        "UpperArm.L": (1, 1, 1),
        "Forearm.L": (-23, 4, 3),
        "Hand.L": (9, 6, -17),
        "Shoulder.R": (0, 3, -1),
        "UpperArm.R": (-16, 16, -13),
        "Forearm.R": (-82, 7, 3),
        "Hand.R": (-15, 8, -91),
        "Ponytail.01": (7, 4, 4),
        "Ponytail.02": (2, 4, 3),
        "PlaitL.01": (12, 5, -10),
        "PlaitR.01": (2, 5, 4),
        "Sash.01": (-9, -5, 0),
        "Sash.02": (1, 4, 0),
    },
    "wave": {
        "Chest": (-2, 4, 5),
        "Head": (3, -12, -12),
        "Neck": (-3, 2, 0),
        "Shoulder.R": (0, 8, 0),
        "UpperArm.R": (-14, 39, 8),
        "Forearm.R": (-19, 93, 4),
        "Hand.R": (2, 0, -90),
        "UpperArm.L": (4, -11, 1),
        "Forearm.L": (-17, -5, 3),
        "Hand.L": (7, 13, 1),
        "Thigh.L": (-14, -3, -3),
        "Shin.L": (44, 0, 0),
        "Foot.L": (-7, 0, 0),
        "Thigh.R": (0, -3.0, 0),
        "Foot.R": (0, 3.0, 0),
        "Ponytail.01": (4, -6, 3),
        "PlaitL.01": (6, 8, 4),
        "PlaitL.03": (3, -5, 3),
        "PlaitR.01": (2, 13, 6),
        "PlaitR.03": (9, -4, 3),
        "Ponytail.02": (6, 4, 8),
        "Sash.01": (-9, -5, 0),
        "Sash.02": (2, 4, 1),
    },
    "bend": {
        "Spine": (4, 0, -4),
        "Chest": (2, -3, -4),
        "Head": (-5, 5, 16),
        "Shoulder.R": (3, 6, 0),
        "UpperArm.R": (-8, 13, 3),
        "Forearm.R": (-84, 11, -10),
        "UpperArm.L": (-8, -32, -18),
        "Forearm.L": (-19, -8, 1),
        "Thigh.L": (-23, -6, 3),
        "Shin.L": (69, 0, 0),
        "Foot.L": (-6, 0, 0),
        "Thigh.R": (0, -3.0, 0),
        "Foot.R": (0, 3.0, 0),
        "Ponytail.01": (2, -5, 3),
        "PlaitL.01": (1, -7, -6),
        "PlaitR.01": (10, -2, -6),
        "Sash.01": (-13, -8, 0),
        "Sash.02": (-5, -4, 0),
    },
}


def channels(arm):
    from ..api import _label

    extra = json.loads(arm.get("astra_channels", "[]"))
    if not isinstance(extra, list) or any(_label(k, "channel", 31) not in arm for k in extra):
        raise ValueError("Invalid registered rig channels")
    return (*EXPRESSIONS, *extra)


def expression(arm, settings):
    values = expression_mix(settings, channels(arm))
    for k, v in values.items():
        arm[k] = v
    arm.update_tag()


def orient(bone, xyz):
    bind = bone.bone.matrix_local.to_quaternion()
    rot = Euler(np.radians(xyz), "XYZ").to_quaternion()
    return bind.inverted() @ rot @ bind


def front_locks(arm):
    """Classify the *designed* fall, including edited shoulder-length guides."""
    head = arm.data.bones.get("Head")
    if head is None:
        return set()
    return {
        j
        for j in range(15)
        if (tip := arm.data.bones.get(f"Fan{j}.03")) and tip.tail_local.y < head.head_local.y
    }


def angles_for(pose, forward=()):
    rotations = POSES[pose].copy()
    if pose in ("wave", "bend"):
        # Counter part of the head twist at the hanging side of a fan.
        for j in range(15):
            gain = max(0.0, ((j - 7) if pose == "wave" else (7 - j)) / 7.0)
            rotations[f"Fan{j}.01"] = ((5.4 if pose == "bend" else 2.4) * gain, 0, 0)
            rotations[f"Fan{j}.02"] = ((2.2 if pose == "bend" else 3.7) * gain, -0.84 * gain, 0)
        # Lift the front fold over the flexed thigh and leave ease at
        # the back of the hip, where the skirt hangs from the waistband.
        for i, amount in enumerate([0.53, 0.87, 0.69, 0.19, 0.03, 0.0, 0.0, 0.22]):
            rotations[f"Pleat.{i + 1:02d}"] = (-amount * (21 if pose == "bend" else 13), -4 * amount, 0)
    elif pose == "present":
        for j in range(8, 15):
            # Locks in front of the clavicle should hang forward. The
            # stronger counter-swing of the nape would push them through
            # the collar as the head turns.
            w = (j - 7) / 7 * (0.15 if j in forward else 1.0)
            rotations[f"Fan{j}.01"] = (9 * w, w, 0)
            rotations[f"Fan{j}.02"] = (4 * w, 0, 0)
        for i, (x, y) in enumerate(zip((-10, -11, -1, 2, 2, 1, 0, -6), (0, -6, -7, -5, 0, 0.5, 1, 0)), 1):
            rotations[f"Pleat.{i:02d}"] = (x, y, 0)
    return rotations


def orient_quat(bone, value):
    bind = bone.bone.matrix_local.to_quaternion()
    bone.rotation_quaternion = bind.inverted() @ value @ bind


PRESENT_KEYS = (
    "Hips",
    *(name + "." + side for side in ("L", "R") for name in ("Thigh", "Shin", "Foot")),
    *(
        f"{name}.{joint:02d}.{side}"
        for side in ("L", "R")
        for name in ("Index", "Middle", "Ring", "Little")
        for joint in range(1, 4)
    ),
)


def plant(arm, t):
    """Find one pelvis height for two flat feet, without scaling either leg.

    Build local rotations from the given rest landmarks, including knee
    offset, reach and stance. The upper and lower legs use minimum swing
    about their own long axes, so changing the pole cannot twist the hip.
    """
    bones = arm.pose.bones
    hips = bones["Hips"]
    center = hips.bone.head_local
    stride = center.z * 1.72
    shift = Vector((-0.038, 0.012, 0)) * (t * stride)
    pelvis = Euler(np.radians([-1.5 * t, 5.0 * t, -6.0 * t]), "XYZ").to_quaternion()
    legs = []
    drop = 0.0
    for side, sign in ((".R", -1), (".L", 1)):
        upper, lower, foot = (bones[name + side] for name in ("Thigh", "Shin", "Foot"))
        hip, knee, ankle = (b.bone.head_local for b in (upper, lower, foot))
        thigh, shin = knee - hip, ankle - knee
        a, b = thigh.length, shin.length
        start = pelvis @ (hip - center) + center + shift
        support = sign < 0
        target = ankle.copy()
        width = max(0.084 if support else 0.060, sign * ankle.x / stride + (0.008 if support else -0.009))
        target.x += t * (sign * stride * width - ankle.x)
        target.y += t * stride * (0.024 if support else -0.066)
        distance = (target - start).xy.length
        if distance >= a + b:
            raise ValueError("Ankle outside leg reach in the edited rig")
        height = sqrt((a + b) ** 2 - distance**2)
        drop = max(drop, start.z - target.z - height + t * t * 0.00043 * stride)
        legs.append((sign, upper, lower, foot, thigh, shin, start, target))
    shift.z -= drop
    orient_quat(hips, pelvis)
    hips.location = hips.bone.matrix_local.to_quaternion().inverted() @ shift
    for sign, upper, lower, foot, thigh, shin, start, target in legs:
        start.z -= drop
        v = target - start
        d = v.normalized()
        axis = (thigh + shin).normalized()
        pole = thigh - axis * axis.dot(thigh)
        towards = Vector((sign * (0.18 if sign < 0 else 0.21), -1, 0)).normalized()
        # At the bind pose the knee may be almost straight. Resolve the
        # singular case using the same forward pole as in the final pose.
        hint = pole.normalized().lerp(towards, t)
        normal = d.cross(hint)
        if normal.length < 1e-5:
            normal = d.cross(towards)
        line = (thigh.length_squared + v.length_squared - shin.length_squared) / (2 * v.length)
        rise = sqrt(max(0, thigh.length_squared - line * line))
        to_knee = line * d + rise * normal.normalized().cross(d)
        turn = Quaternion((0, 0, 1), radians(-9 * t if sign < 0 else 0))
        above = (turn @ thigh).rotation_difference(to_knee) @ turn
        below = (turn @ shin).rotation_difference(v - to_knee) @ turn
        yaw = Quaternion((0, 0, 1), radians((-12 if sign < 0 else 5) * t))
        orient_quat(upper, pelvis.inverted() @ above)
        orient_quat(lower, above.inverted() @ below)
        orient_quat(foot, below.inverted() @ yaw)


def relax(arm, t):
    """Curl fingers successively towards the palm, preserving their spread."""
    bones = arm.pose.bones
    for side, sign, amounts in ((".R", -1, (2.0, 7.0, 15.0, 23.0)), (".L", 1, (10.0, 14.0, 19.0, 23.0))):
        little = bones["Little.01" + side].bone.head_local
        first = bones["Index.01" + side].bone.head_local
        axis = sign * (little - first).normalized()
        for finger, angle in zip(("Index", "Middle", "Ring", "Little"), amounts):
            for joint, fraction in enumerate((0.34, 0.48, 0.18), 1):
                bone = bones[f"{finger}.{joint:02d}" + side]
                orient_quat(bone, Quaternion(axis, radians(angle * fraction * t)))


def fitting(arm, pose, t):
    """Rotate the clavicle and solve the arm in the rest frame, without a stored rig scale."""
    bones = arm.pose.bones

    def set_rotation(bone, q):
        orient_quat(bone, Quaternion().slerp(q, t))

    for suffix, sign in ((".R", -1), (".L", 1)):
        shoulder, upper, fore, hand = [
            bones[k + suffix] for k in ("Shoulder", "UpperArm", "Forearm", "Hand")
        ]
        base, start, elbow, wrist = [p.bone.head_local for p in (shoulder, upper, fore, hand)]
        a, b = elbow - start, wrist - elbow
        touching = pose == "hand_mouth" and suffix == ".R"
        lift = {"arms_down": -2, "arms_level": 13, "arms_up": 29}.get(pose, 5 if touching else -2)
        clavicle = Quaternion((0, 1, 0), radians(-sign * lift))
        origin = base + clavicle @ (start - base)
        if touching:
            # The control point is the wrist, leaving room in front of the lips for fingers.
            head = bones["Head"].bone
            scale = head.length
            lips = head.head_local + Vector((-0.045, -0.76, 0.1)) * scale
            fingers = bones["Middle.03.R"].bone.tail_local - wrist
            # Approach across the front of the face. A vertical palm forces
            # the forearm through the inside of the upper arm on short rigs.
            target = lips - Vector((0.28, 0.54, 0.82)).normalized() * fingers.length
            v = target - origin
            d = v.normalized()
            length = min(a.length + b.length - 1e-5, max(abs(a.length - b.length) + 1e-5, v.length))
            pole = Vector((-0.56, -0.24, -1))
            axis = (pole - d * d.dot(pole)).normalized()
            s = (a.length_squared + length**2 - b.length_squared) / (2 * length)
            to_elbow = d * s + axis * sqrt(max(0, a.length_squared - s * s))
            to_wrist = d * length - to_elbow
        elif pose == "arms_level":
            to_elbow = to_wrist = Vector((sign, 0, 0))
        elif pose == "arms_up":
            to_elbow = Vector((sign * 0.34, -0.15, 1))
            to_wrist = Vector((sign * 0.19, -0.28, 1))
        else:
            to_elbow = Vector((sign * 0.159, 0.034, -1))
            # Leave the fingers outside the hip even when the elbow hangs close.
            outside = abs(bones["Thigh" + suffix].bone.head_local.x)
            spread = max(0.22, min(0.49, (outside + 0.68 * b.length - abs(start.x)) / (1.57 * b.length)))
            to_wrist = Vector((sign * spread, -0.154, -1))
        above = (clavicle @ a).rotation_difference(to_elbow) @ clavicle
        below = (above @ b).rotation_difference(to_wrist) @ above
        set_rotation(shoulder, clavicle)
        set_rotation(upper, clavicle.inverted() @ above)
        set_rotation(fore, above.inverted() @ below)
        if touching:
            palm = (below @ fingers).rotation_difference(lips - (origin + d * length)) @ below
            set_rotation(hand, below.inverted() @ palm)
    if pose in ("arms_down", "hand_mouth"):
        relax(arm, t * 0.74)


def set_pose(arm, pose, amount=1.0, overrides=None):
    if not arm.get("atelier_rig") or pose not in POSES:
        raise ValueError("Choose an Atelier armature and pose")
    t = number(amount, 0, 1, "pose amount")
    if pose == "present" and t and any(k not in arm.pose.bones for k in PRESENT_KEYS):
        raise ValueError("Restore the Atelier leg and finger bones before posing")
    if pose in ARM_POSES and t:
        need = {k + "." + s for s in ("R", "L") for k in ("Shoulder", "UpperArm", "Forearm", "Hand")}
        if pose in ("arms_down", "hand_mouth"):
            need.update(PRESENT_KEYS)
        if (need | {"Head"}) - set(arm.pose.bones.keys()):
            raise ValueError("Restore the arm and finger bones before fitting")
    rotations = angles_for(pose, front_locks(arm) if pose == "present" else ())
    rotations.update(overrides or {})
    for bone in arm.pose.bones:
        bone.rotation_mode = "QUATERNION"
        bone.location = (0, 0, 0)
        bone.scale = (1, 1, 1)
        q = orient(bone, rotations.get(bone.name, (0, 0, 0)))
        bone.rotation_quaternion = Quaternion().slerp(q, t)
    if pose in ARM_POSES and t:
        fitting(arm, pose, t)
        for key, value in (overrides or {}).items():
            if key in arm.pose.bones:
                b = arm.pose.bones[key]
                b.rotation_quaternion = Quaternion().slerp(orient(b, value), t)
    if pose == "present" and t:
        plant(arm, t)
        relax(arm, t)
    arm.update_tag()
