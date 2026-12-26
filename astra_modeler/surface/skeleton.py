# SPDX-License-Identifier: GPL-3.0-or-later
"""A local-space FK skeleton for the Astra figure with fitted hand, garment and lock weights."""

from fnmatch import fnmatchcase

import numpy as np

from ..character import hands, profiles
from ..character.geometry import Frame


def ease(t):
    v = np.clip(t, 0, 1)
    return v * v * (3 - 2 * v)


def center_at(xyz, z):
    nearest = np.argsort(abs(xyz[:, 2] - z))[: max(14, len(xyz) // 55)]
    p = xyz[nearest]
    return np.r_[(p[:, :2].min(0) + p[:, :2].max(0)) * 0.5, z]


class WeightedHand(hands.Cage):
    """Build the same palm cage, tracking generated digit rings by ownership."""

    def __init__(self, state):
        super().__init__(
            state.get("curl", hands.POSES[state.get("pose", "relaxed")]),
            state.get("spread", 0.72),
            state.get("opposition", 0.49),
        )
        self.groups = {}
        self.palm()

    def finger(self, index, base):
        first = len(self.verts)
        super().finger(index, base)
        name = hands.NAMES[index]
        self.groups[name] = (
            first,
            len(self.verts),
            np.array([self.bases[name], *self.joints[-2:], self.tips[name]]),
        )

    def weights(self, levels):
        # Subdivide scalar weights on exactly the same topology and stencils as the skin.
        # Spatial nearest-bone weights would bleed across adjacent or curled fingertips.
        w = np.zeros((len(self.verts), 16))
        w[:, 0] = 1
        for i, (start, end, joints) in enumerate(self.groups.values()):
            centers = np.asarray(self.verts[start:end]).reshape(-1, 14, 3).mean(axis=1)
            if len(centers) != 14:
                raise ValueError("Unsupported hand cage")
            d0 = np.linalg.norm(centers - joints[0], axis=1)
            root = ease(d0 / 0.068)
            ring = np.arange(len(centers))
            a = ease((ring - 2.24) / 3.52)
            b = ease((ring - 6.62) / 2.76)
            blend = np.column_stack([1 - root, root * (1 - a), root * (a - b), root * b])
            w[start:end, [0, 3 * i + 1, 3 * i + 2, 3 * i + 3]] = np.repeat(blend, 14, axis=0)
        faces = self.faces
        for _ in range(levels):
            w, faces = hands.subdivide(w, faces)
        return w


class Skeleton:
    def __init__(self, frame, row):
        if row.get("part") != "figure":
            raise ValueError("Armature binding needs a full Astra figure")
        self.frame = frame
        self.row = row
        self.inv = np.linalg.inv(frame.basis)
        self.bones = {}
        self.assigned = {}
        self.data = {}
        self.groups = {}
        self.body()
        for sign, side in ((1, "L"), (-1, "R")):
            self.limbs(sign, side)
        self.skirt()
        self.hair()
        self.other()
        if set(self.assigned) != set(frame.pieces):
            raise ValueError("Missing weight assignments")

    def local(self, p):
        return (np.asarray(p) - self.frame.offset) @ self.inv.T

    def pin(self, k):
        return self.local(self.frame.pins[k])

    def points(self, k):
        if k not in self.data:
            self.data[k] = self.local(self.frame.pieces[k].points)
        return self.data[k]

    def bone(self, name, head, tail, parent, collection, axis=None):
        head, tail = np.array(head), np.array(tail)
        if (
            name in self.bones
            or (parent and parent not in self.bones)
            or np.linalg.norm(head - tail) < 1e-5
        ):
            raise ValueError("Invalid bone placement: " + name)
        self.bones[name] = dict(head=head, tail=tail, parent=parent, group=collection, axis=axis)
        self.groups[collection] = self.groups.get(collection, 0) + 1
        return name

    def bind(self, key, names, weights=None):
        names = [names] if isinstance(names, str) else list(names)
        if key in self.assigned or any(b not in self.bones for b in names):
            raise ValueError("Invalid weight target " + key)
        if weights is not None:
            weights = np.asarray(weights, float)
            if (
                weights.shape != (len(self.frame.pieces[key].points), len(names))
                or np.min(weights) < -1.0e-6
                or not np.allclose(weights.sum(1), 1, atol=1.0e-5)
            ):
                raise ValueError("Weights must sum to one on " + key)
        self.assigned[key] = (names, weights)

    def pair(self, key, first, second, t):
        w = ease(t)
        self.bind(key, [first, second], np.column_stack([1 - w, w]))

    def body(self):
        self.bone("Root", [0, 0, 0.04], [0, -0.85, 0.04], None, "Body")
        self.bone("Hips", [0, 0.03, 5.96], [0, 0.025, 6.765], "Root", "Body")
        self.bone("Spine", [0, 0.025, 6.765], [0, 0, 7.37], "Hips", "Body")
        self.bone("Chest", [0, 0, 7.37], [0, 0, 8.27], "Spine", "Body")
        self.bone("Neck", [0, 0, 8.27], [0, 0.021, 8.521], "Chest", "Body")
        self.bone("Head", [0, 0.021, 8.521], center_at(self.points("Face.Head"), 9.45), "Neck", "Body")

    def limbs(self, sign, side):
        tag = "." + side
        shoulder = self.pin("Sleeve" + tag + ".Shoulder")
        wrist = self.pin("Hand" + tag + ".Wrist")
        sleeve = "Sleeve" + tag + ".Cloth"
        elbow = center_at(self.points(sleeve), 7.045)
        elbow[1] += 0.034
        clavicle = self.bone("Shoulder" + tag, [0.12 * sign, 0, 8.15], shoulder, "Chest", "Arms")
        upper = self.bone("UpperArm" + tag, shoulder, elbow, clavicle, "Arms")
        fore = self.bone("Forearm" + tag, elbow, wrist, upper, "Arms")
        hand = self.bone("Hand" + tag, wrist, self.pin("Hand" + tag + ".Middle.Base"), fore, "Arms")
        outfit = self.points(sleeve)
        elbow_t = ease((7.36 - outfit[:, 2]) / 0.62)
        dist = (outfit - shoulder) @ (elbow - shoulder) / np.linalg.norm(elbow - shoulder)
        root = 0.36 * (1 - ease((dist + 0.06) / 0.36))
        self.bind(sleeve, [clavicle, upper, fore], np.stack([root, 1 - elbow_t - root, elbow_t], axis=1))
        for k in self.frame.pieces:
            if k.startswith("Sleeve" + tag + ".") and k != sleeve:
                self.bind(k, fore)
        self.fingers(side, hand)
        thigh = "Tights" + tag
        points = self.points(thigh)
        hip = center_at(points, 6.086)
        knee = center_at(points, 3.39)
        ankle = center_at(self.points("Boot" + tag + ".Upper"), 0.81)
        foot = self.pin("Boot" + tag + ".Toe")
        upper = self.bone("Thigh" + tag, hip, knee, "Hips", "Legs")
        lower = self.bone("Shin" + tag, knee, ankle, upper, "Legs")
        end = self.bone("Foot" + tag, ankle, foot, lower, "Legs")
        z = points[:, 2]
        root = ease((z - 5.82) / 0.43)
        shin = ease((3.62 - z) / 0.47)
        self.bind(thigh, ["Hips", upper, lower], np.stack([root, 1 - root - shin, shin], axis=1))
        for k in self.frame.pieces:
            if k.startswith("Boot" + tag + "."):
                self.pair(k, lower, end, (1.06 - self.points(k)[:, 2]) / 0.51)

    def fingers(self, side, parent):
        rule = hands.hand_options(self.row.get("hands", {}), side)
        placement = hands.placement(Frame({}, self.frame.quality), "figure", side, rule)
        cage = WeightedHand(rule)
        key = "Hand." + side + ".Skin"
        bones = [parent]
        for name, (_, _, joints) in cage.groups.items():
            positions = placement.world(joints)
            for matches, field, _ in profiles.filters(self.row.get("profiles", [])):
                if any(fnmatchcase(key, m) for m in matches):
                    positions = field(positions)
            prev = parent
            for i, (a, b) in enumerate(zip(positions, positions[1:])):
                prev = self.bone(
                    f"{name}.{i + 1:02d}.{side}", a, b, prev, "Fingers." + side, placement.basis[:, 1]
                )
                bones.append(prev)
            nail = "Hand." + side + ".Nail." + name
            if nail in self.frame.pieces:
                self.bind(nail, prev)
        self.bind(key, bones, cage.weights(self.frame.q(1, 2)))

    def skirt(self):
        piece = self.points("Skirt.Shell")
        top, bottom = np.max(piece[:, 2]), np.min(piece[:, 2])
        levels = top + (bottom - top) * np.array([0.01, 0.50, 0.975])
        rings = []
        count = 8
        for z in levels:
            near = piece[np.argsort(abs(piece[:, 2] - z))[: max(32, len(piece) // 50)]]
            c = (np.min(near, 0) + np.max(near, 0)) * 0.5
            w = np.ptp(near, axis=0) * 0.48
            rings.append([c[0], c[1], z, w[0], w[1]])
        rings = np.array(rings)
        names = ["Hips"]
        for i, a in enumerate(np.arange(count) * 2 * np.pi / count):
            rail = rings[:, :3].copy()
            rail[:, :2] += rings[:, 3:] * [np.sin(a), -np.cos(a)]
            first = self.bone(f"Skirt.{i + 1:02d}.A", rail[0], rail[1], "Hips", "Skirt")
            last = self.bone(f"Skirt.{i + 1:02d}.B", rail[1], rail[2], first, "Skirt")
            names.extend([first, last])
        for k in self.frame.pieces:
            if not k.startswith("Skirt."):
                continue
            x, y, z = self.points(k).T

            def at(i):
                return np.interp(z, levels[::-1], rings[::-1, i])

            a = np.arctan2((x - at(0)) / np.maximum(0.05, at(3)), (at(1) - y) / np.maximum(0.05, at(4)))
            angular = (a * count / (2 * np.pi)) % count
            t = (top - z) / (top - bottom)
            f = ease((t - 0.046) / 0.21)
            g = ease((t - 0.35) / 0.3)
            weights = np.zeros((len(z), len(names)))
            weights[:, 0] = 1 - f
            for i in range(count):
                d = np.abs(angular - i)
                frac = ease(1 - np.minimum(d, count - d))
                weights[:, 2 * i + 1] = frac * f * (1 - g)
                weights[:, 2 * i + 2] = frac * f * g
            self.bind(k, names, weights)

    def hair(self):
        ids = [k for k in self.frame.pieces if k.startswith("Hair.") and k + ".Root" in self.frame.pins]
        for k in ids:
            p = self.pin(k + ".Root")
            q = self.pin(k + ".Tip")
            if p[2] - q[2] < 0.70:
                continue
            xyz = self.points(k)
            mid = center_at(xyz, (p[2] + q[2]) * 0.5)
            first = self.bone(k + ".A", p, mid, "Head", "Hair")
            last = self.bone(k + ".B", mid, q, first, "Hair")
            t = (p[2] - xyz[:, 2]) / (p[2] - q[2])
            f = ease(t / 0.27)
            g = ease((t - 0.34) / 0.32)
            self.bind(k, ["Head", first, last], np.stack([1 - f, f * (1 - g), f * g], axis=1))

    def other(self):
        for side in "LR":
            key = f"Face.{side}.Ear.Drop.Gem"
            if key in self.frame.pins:
                end = self.pin(key)
                self.bone("Pendant." + side, end + [0, 0, 0.126], end, "Head", "Accessories")
        for k in self.frame.pieces:
            if k in self.assigned:
                continue
            if k.startswith("Face.") and ".Ear.Drop." in k and "Pendant." + k.split(".")[1] in self.bones:
                self.bind(k, "Pendant." + k.split(".")[1])
            elif k.startswith(("Face.", "Hair.")):
                self.bind(k, "Head")
            elif k.startswith(("Bag.", "Belt.", "Tights.")):
                self.bind(k, "Hips")
            elif k == "Shirt.Neck":
                z = self.points(k)[:, 2]
                head = ease((z - 8.37) / 0.26)
                neck = ease((z - 8.18) / 0.205)
                self.bind(
                    k,
                    ["Chest", "Neck", "Head"],
                    np.column_stack([1 - neck, neck * (1 - head), neck * head]),
                )
            elif k.startswith("Ribbon.") or k.startswith("Shirt.Collar."):
                self.bind(k, "Chest")
            else:
                z = self.points(k)[:, 2]
                chest = ease((z - 7.015) / 0.79)
                base = 1 - ease((z - 6.92) / 0.32)
                self.bind(
                    k,
                    ["Hips", "Spine", "Chest"],
                    np.column_stack([base, (1 - base) * (1 - chest), (1 - base) * chest]),
                )
