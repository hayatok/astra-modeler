# SPDX-License-Identifier: GPL-3.0-or-later
"""Model-space helpers. X is character left, Y points back, V measures down from the crown."""

import numpy as np

from ..character.geometry import angles, section, stack
from ..surface.skeleton import ease

FLOOR = 988.0
CROWN = 42.0
NECK = 150.0
SHOULDER = 214.0
HIP = 442.0
ANKLE = 872.0
WRIST = 433.0


def ramp(x, a, b):
    return ease((np.asarray(x) - a) / (b - a))


def bell(x, origin, width):
    return np.exp(-np.square((x - origin) / width))


def unit(v):
    v = np.asarray(v)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-10)


def sampled(table, steps):
    table = np.asarray(table)
    x = table[:, 0]
    ts = np.r_[np.linspace(x[:-1], x[1:], steps, endpoint=False).T.ravel(), x[-1]]
    return ts, section(table, ts)


def tube(table, n=32, steps=1):
    t, data = sampled(table, steps)
    x, y, rx, ry = data.T
    a = angles(n)[None, :]
    return stack(x[:, None] + rx[:, None] * np.sin(a), y[:, None] - ry[:, None] * np.cos(a), t[:, None])


def volume(points, faces):
    # Fan-triangulate all n-gons; keep the control topology in the editable mesh.
    p = points - points.mean(axis=0)
    triangles = np.array(
        [(f[0], f[i], f[i + 1]) for f in faces for i in range(1, len(f) - 1)], dtype=np.int32
    )
    a, b, c = p[triangles].transpose((1, 0, 2))
    return np.einsum("ij,ij->", a, np.cross(b, c)) / 6.0


def ribbon(g, key, role, outer, inner, colors=None):
    from ..character.geometry import panel

    if colors is not None:
        values = np.broadcast_to(colors, outer.shape)
        colors = np.concatenate([values, values * 0.76]).reshape(-1, 3)
    panel(g, key, role, outer, inner, colors=colors)


def stroke(g, key, role, path, width, *, closed=False, depth=None, axis=None, n=6, steps=1):
    return g.cord(key, role, path, width, depth, closed=closed, axis=axis, n=n, steps=steps)


class Proportions:
    """Warp a shared rest shape, costume, finger landmarks and bind joints together.

    Arm membership is inherited along the cage, never inferred from distance to a
    sleeve. Depth, centre and radius remain independent through each limb.
    """

    def __init__(self, body, sculpt=(), sleeve="bare"):
        self.jacket = sleeve == "bolero"
        self.sculpt = sculpt
        self.b = body
        self.torso = (body["torso"] - 1) * (HIP - SHOULDER)
        self.floor = FLOOR + self.torso + (body["legs"] - 1) * (ANKLE - HIP)
        self.crown = NECK + (CROWN - NECK) * body["head"]
        self.unit = body["height"] / (self.floor - self.crown)
        self.width = [
            (137, 1.0),
            (184, 1.0),
            (200, body["shoulders"]),
            (227, body["shoulders"]),
            (258, body["chest"]),
            (315, body["waist"]),
            (346, body["waist"]),
            (410, body["hips"]),
            (480, body["hips"]),
            (620, 1.0),
            (940, 1.0),
        ]

        self.forearm = self.forearm_room()

    def forearm_room(self):
        """How far should a lowered arm open to pass the pelvis and thigh?

        Sample the inner arm at its *new* heights and look up the corresponding
        cross sections of the trunk. Combining long arms, high elbows and a
        short torso can put the thickest part of the forearm beside the hip.
        """
        from .body import ARM

        b = self.b
        v, x, _, radius, _, _ = np.array(ARM, float).T
        v = np.r_[v, 433, 454, 473, 494]
        x = np.r_[x, 139, 140, 142, 148]
        radius = np.r_[radius, 10.0, 15.0, 22.0, 18.0]
        phase = np.clip((v - SHOULDER) / (WRIST - SHOULDER), 0, 1)
        span = 67 * (b["shoulders"] - 1) + 72 * phase * (b["spread"] - 1)
        inner = x + span - radius * b["arms"]
        u = phase + 2 * (b["elbow"] - 1) * phase * (1 - phase)
        reach = v + (b["reach"] * u - phase) * (WRIST - SHOULDER)
        level = np.interp(reach, [SHOULDER, HIP + self.torso, self.floor], [SHOULDER, HIP, FLOOR])
        outer = np.interp(
            level,
            [296, 325, 355, 374, 393, 410, 437, 475, 528, 590, 640],
            [46, 42, 52, 64, 75, 80, 84, 86, 84, 74, 70],
        )
        outer *= np.interp(
            level, [295, 325, 355, 410, 475, 590], [1, b["waist"], b["waist"], b["hips"], b["hips"], 1.0]
        )
        outer += max(0.0, b["thighs"] - 1) * 42 * ramp(level, 474, 529)
        # Fade in around the elbow, translating the complete hand as a unit.
        window = ramp(v, 242, 390)
        need = (outer + 3.0 - inner) / np.maximum(0.22, window)
        return max(0.0, float(np.max(need[v >= 303])))

    def warp(self, pts, region="torso", arm=None):
        b = self.b
        p = np.asarray(pts, dtype=float)
        x, y, t = np.moveaxis(p, -1, 0)
        if region == "head":
            return (p - [0, 0, NECK]) * b["head"] + [0, b["upper_offset"], NECK]
        w = section(self.width, t)[..., 0]
        width = w * x
        depth = 1 + (b["depth"] - 1) * ramp(t, 162, 236) * ramp(t, 907, 821)
        deep = y * depth
        level = t + (b["legs"] - 1) * np.clip(t - HIP, 0, ANKLE - HIP)
        length = self.torso * np.clip((t - SHOULDER) / (HIP - SHOULDER), 0, 1)
        level = level + length
        if region in ("skin", "leg", "foot", "shorts"):
            spread = ramp(t, 495, 628)
            settle = ramp(t, 635, 836)
            extend = (b["stance"] - 1) * 67.0 * settle + (b["knees"] - 1) * 44.0 * (spread - settle)
            cx = np.sign(x) * np.interp(t, [440, 510, 603, 650, 741, 840], [42, 45, 45, 46, 58, 67])
            cy = np.interp(t, [457, 556, 633, 735, 848], [7, 2, -9, 13, 8])
            f = (b["calves"] - 1) * ramp(t, 597, 692) * ramp(t, 860, 785)
            thigh = (b["thighs"] - 1) * ramp(t, 471, 532) * ramp(t, 688, 600)
            # Increase the gap along with the radius before the knees diverge.
            spacing = (cx + np.sign(x) * extend) * w
            radius = w + thigh + f
            width = spacing + (x - cx) * radius
            width += np.sign(x) * 17.0 * np.maximum(thigh, 0) * ramp(t, 622, 535)
            deep = deep + (f + thigh) * (y - cy)
        if region == "arm" or arm is not None:
            weight = 1 if arm is None else arm
            side = np.sign(x)
            u = np.clip((t - SHOULDER) / (WRIST - SHOULDER), 0, 1)
            center = side * np.interp(u, [0, 0.50, 1], [67, 97, 139])
            reach = 67 * (b["shoulders"] - 1) + 72 * u * (b["spread"] - 1)
            # Reserve a moving channel between the inner upper arm and the
            # ribs for a broad chest, developed biceps or a narrow rest pose.
            clearance = max(
                0.0,
                53.0 * (b["chest"] - 1)
                - 67.0 * (b["shoulders"] - 1)
                - 13.0 * (b["spread"] - 1)
                + 16.0 * (b["arms"] - 1)
                + 1.76,
            )
            if self.jacket:
                # Leave room for a sleeve, an outer panel and their linings.
                clearance += 13.8
                reach += clearance * ramp(t, 187, 246) * ramp(t, 458, 263)
            else:
                reach += clearance * ramp(t, 198, 243) * ramp(t, 430, 258)
            reach += self.forearm * ramp(t, 242, 390)
            r = (b["arms"] - 1) * ramp(t, 204, 255) * ramp(t, 457, 405)
            width = width + (x + side * reach + (x - center) * r - width) * weight
            deep = deep + (y + (y - 4) * r - deep) * weight
            segment = u + 2.0 * (b["elbow"] - 1.0) * u * (1.0 - u)
            level += (
                t + (b["reach"] * segment - u) * (WRIST - SHOULDER) * ramp(t, 232, 282) - level
            ) * weight
        # Slope from the base of the neck to the acromion. Use the same
        # longitudinal field on exposed shoulders, sleeve cuffs and joints.
        level += b["slope_offset"] * ramp(abs(x), 23, 78) * ramp(t, 159, 194) * ramp(t, 284, 219)
        # Distribute posture in the sagittal plane. These offsets move
        # cross-section centres without inflating the body. Anchor both
        # heels, keep each arm hanging below its shoulder, and share the
        # same field with the clothes and the rest skeleton.
        shift = b["upper_offset"] + (b["hip_offset"] - b["upper_offset"]) * ramp(t, 204, 355)
        shift += (b["knee_offset"] - b["hip_offset"]) * ramp(t, 437, 630)
        shift -= b["knee_offset"] * ramp(t, 631, 863)
        if region == "arm" or arm is not None:
            shift += (b["upper_offset"] - shift) * weight
        return stack(width, deep + shift, level)

    def world(self, pts, region="torso", arm=None):
        from .brush import move

        p = move(pts, self.warp(pts, region, arm), region, self.sculpt)
        return (p - [0, 0, self.floor]) * [self.unit, self.unit, -self.unit]

    def location(self, group):
        if group.startswith(("Face.", "Hair.")):
            return "head"
        if group.startswith(("Arm.", "Hand.")):
            return "arm"
        if group.startswith("Boot."):
            return "foot"
        if group.startswith("Shorts."):
            return "shorts"
        return "torso"
