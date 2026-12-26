# SPDX-License-Identifier: GPL-3.0-or-later
"""A short original greeting for inspecting forward kinematics, face controls and follow-through."""

import math

import numpy as np
from mathutils import Euler, Matrix, Quaternion, Vector

from .expressions import EXPRESSIONS, set_values


def _euler(x=0, y=0, z=0):
    return Euler(tuple(math.radians(a) for a in (x, y, z)), "XYZ").to_quaternion()


def _basis(axis, palm):
    y = Vector(axis).normalized()
    z = Vector(palm)
    x = y.cross(z).normalized()
    return Matrix((x, y, y.cross(x))).transposed().to_quaternion()


def _curve(t, points):
    xs = np.array(points, float)
    return float(np.interp(t, xs[:, 0], xs[:, 1]))


def _q(arm, key, rotation):
    rest = arm.data.bones[key].matrix_local.to_quaternion()
    return rest.inverted() @ rotation @ rest


def _axis(arm, key):
    b = arm.data.bones[key]
    return (b.tail_local - b.head_local).normalized()


def _reach(arm, wave, amount):
    upper = "UpperArm.L"
    fore = "Forearm.L"
    raised = _axis(arm, upper).rotation_difference(Vector((0.843, -0.272, -0.56)).normalized())
    lower = (raised @ _axis(arm, fore)).rotation_difference(
        Vector((0.043, -0.38, 0.946)).normalized()
    ) @ raised
    edge = arm.data.bones["Little.01.L"].head_local - arm.data.bones["Index.01.L"].head_local
    center = _axis(arm, "Hand.L")
    palm = center.cross(edge)
    if palm.x > 0:
        palm.negate()
    hand = _basis((0.026, 0.075, 1.0), (-0.15, -1.0, 0.064)) @ _basis(center, palm).inverted()
    # Place the upper arm first, then express the forearm and palm relative to it.
    quats = {
        upper: raised,
        fore: raised.inverted() @ lower,
        "Hand.L": lower.inverted() @ _euler(-3, 21 * wave, 4 * wave) @ hand,
    }
    return {k: _q(arm, k, Quaternion().slerp(q, amount)) for k, q in quats.items()}


def _open_fingers(arm, row):
    from ..character import hands
    from ..character.geometry import Frame
    from .skeleton import WeightedHand

    rule = hands.hand_options(row.get("hands", {}), "L")
    placement = hands.placement(Frame({}, "draft"), "figure", "L", rule)
    rule.update(curl=[0.16, 0.05, 0.105, 0.127, 0.176], spread=0.87)
    target = WeightedHand(rule)
    adjustments = {}
    for finger, (_, _, points) in target.groups.items():
        prev = Quaternion()
        for i, axis in enumerate(np.diff(placement.world(points), axis=0)):
            key = f"{finger}.{i + 1:02d}.L"
            orientation = _axis(arm, key).rotation_difference(Vector(axis).normalized())
            adjustments[key] = _q(arm, key, prev.inverted() @ orientation)
            prev = orientation
    return adjustments


def pose(arm, t, fingers):
    # Times in frames. All channels have an explicit return to the start at frame 97.
    lift = _curve(
        t,
        [
            (1, 0),
            (10, 0.041),
            (18, 0.32),
            (26, 0.76),
            (33, 1),
            (67, 1),
            (73, 0.88),
            (82, 0.32),
            (92, 0.017),
            (97, 0),
        ],
    )
    wave = _curve(
        t,
        [
            (1, 0),
            (26, 0),
            (32, 0.43),
            (38, -0.72),
            (45, 0.83),
            (52, -0.83),
            (59, 0.79),
            (66, -0.51),
            (74, 0),
            (97, 0),
        ],
    )
    smile = _curve(t, [(1, 0), (13, 0.24), (31, 1), (70, 0.94), (88, 0.19), (97, 0)])
    lag = _curve(t, [(1, 0), (16, -0.07), (34, 0.93), (51, 0.77), (66, 0.93), (84, 0.47), (97, 0)])
    bend = _curve(t, [(1, 0), (10, -0.26), (29, 1), (61, 0.76), (79, -0.16), (97, 0)])
    move = _reach(arm, wave, lift)
    amounts = {"Bright": smile, "Look.L": max(0, bend) * 0.21, "Look.R": max(0, -bend) * 0.45}
    blink = _curve(t, [(1, 0), (9, 0), (12, 1), (15, 0), (57, 0), (60, 1), (63, 0), (97, 0)])
    if blink:
        amounts.pop("Look.L")
        amounts.pop("Look.R")
        amounts["Blink"] = blink
    others = {
        "Spine": (1.6 * bend, -1.7 * bend, -2.6 * bend),
        "Chest": (2.2 * bend, -1.7 * bend, -4.1 * bend),
        "Neck": (-1.6 * bend, -0.81 * bend, 5.5 * bend),
        "Head": (-3.0 * bend, -3.38 * bend, 8.75 * bend),
        "Shoulder.L": (0, -4.7 * lift, -2.0 * lift),
        "UpperArm.R": (-3 * lift, 8 * lift, -2 * lift),
        "Forearm.R": (-8 * lift, -1 * lift, -2 * lift),
        "Hand.R": (-3 * lift, 1 * lift, 3 * lift),
    }
    for k, v in others.items():
        move[k] = _q(arm, k, _euler(*v))
    for b in arm.pose.bones:
        key = b.name
        if key.startswith("Hair."):
            end = key.endswith(".B")
            angle = (lag - bend) * 0.83
            follow = (lag if end else bend) * (0.82 if end else 0.61)
            # Compensate the neck turn at the roots. The free lengths trail it.
            if key.startswith("Hair.Curl") or ".Loop" in key or ".Flyaway" in key or ".Tendril" in key:
                front = ".Tendril" in key
                clear = max(abs(bend), abs(lag), lift)
                margin = (-13.6 if front else 7.5) * clear
                if end:
                    swing = (-0.23 * margin, 1.91 * follow + angle, -2.2 * follow)
                else:
                    swing = (4.6 * bend + margin, 4.0 * bend + 1.16 * angle, -13.6 * bend)
                move[key] = _q(arm, key, _euler(*swing))
        elif key.startswith("Pendant."):
            move[key] = _q(arm, key, _euler(0.6 * bend, 1.8 * lag + 2.1 * wave * lift, -1.5 * bend))
        elif key.startswith("Skirt."):
            angle = (int(key.split(".")[1]) - 1) * np.pi / 4
            s = math.sin(angle)
            c = math.cos(angle)
            wind = (0.88 if key.endswith(".A") else 0.52) * lag
            move[key] = _q(arm, key, _euler(-wind * 1.7 * c, -wind * (1.78 * s + 1.53), wind * 2.85))
        elif key in fingers:
            move[key] = Quaternion().slerp(fingers[key], lift)
    set_values(arm, amounts)
    return move


def keyframes(scene, arm, row):
    if not arm.get("astra_rig") or arm.animation_data and arm.animation_data.action:
        raise ValueError("Use a fresh Astra stage armature")
    frames = (
        1,
        6,
        9,
        10,
        12,
        15,
        18,
        22,
        26,
        29,
        32,
        33,
        38,
        43,
        45,
        52,
        57,
        59,
        60,
        63,
        66,
        67,
        73,
        79,
        82,
        88,
        92,
        97,
    )
    last = {}
    fingers = _open_fingers(arm, row)
    for t in frames:
        rotations = pose(arm, t, fingers)
        for name, q in rotations.items():
            bone = arm.pose.bones[name]
            if name in last and q.dot(last[name]) < 0:
                q.negate()
            last[name] = q
            bone.rotation_mode = "QUATERNION"
            bone.rotation_quaternion = q
            bone.keyframe_insert("rotation_quaternion", frame=t, group=name)
        for name in EXPRESSIONS:
            arm.keyframe_insert('["' + name + '"]', frame=t, group="Expression")
    action = arm.animation_data.action
    action.name = "Astra • A small hello"
    scene.frame_start = 1
    scene.frame_end = 96
    scene.render.fps = 24
    scene.render.fps_base = 1.0
    for frame, name in [
        (1, "Rest"),
        (12, "Blink"),
        (33, "Greet"),
        (45, "Wave"),
        (60, "Joy"),
        (82, "Lower"),
    ]:
        scene.timeline_markers.new(name, frame=frame)
    scene.frame_set(43)
    return dict(
        action=action.name, start=1, end=96, repeat=97, fps=24, keys=len(frames), animated_bones=len(last)
    )
