# SPDX-License-Identifier: GPL-3.0-or-later
"""One branched surface from neck to toes, with shared armholes, pelvis and wrist seams."""

import numpy as np
from mathutils.bvhtree import BVHTree

from ..character.geometry import angles, mix, rotation, section, stack
from ..character.hands import POSES, nail, subdivide
from ..surface.skeleton import WeightedHand
from .geometry import bell, ramp

# V, lateral radius, front and back extents. The shoulders bridge a hole
# in each side of the upper rib cage. There are no interior caps at joints.
TORSO = [
    (133, 18, 14, 19),
    (154, 16, 14, 18),
    (172, 16, 15, 18),
    (181, 17, 17, 20),
    (187, 24, 19, 22),
    (191, 37, 23, 25),
    (194, 56, 27, 28),
    (199, 57, 30, 30),
    (205, 57, 32, 32),
    (211, 56, 35, 33),
    (218, 55, 37, 34),
    (225, 54, 40, 35),
    (232, 54, 43, 35),
    (238, 53, 45, 34),
    (242, 52, 46, 34),
    (249, 52, 47, 33),
    (258, 52, 46, 32),
    (270, 51, 45, 30),
    (282, 48, 43, 28),
    (294, 46, 41, 26),
    (310, 43, 39, 25),
    (325, 41, 37, 25),
    (342, 45, 39, 28),
    (356, 52, 40, 34),
    (374, 63, 42, 42),
    (393, 74, 44, 51),
    (410, 79, 45, 57),
    (424, 82, 44, 60),
    (438, 83, 42, 59),
    (450, 83, 39, 54),
]
# V, center X and Y, coronal / sagittal radii and frontal tilt of a cross-section.
ARM = [
    (218.5, 55, 3, 12.4, 25, -24),
    (222, 61, 3, 15.7, 25, -21),
    (225, 65.8, 3.3, 17.3, 25, -18.7),
    (230, 68, 4, 18.6, 24, -14),
    (235, 69.5, 4.5, 18.6, 23, -9.7),
    (241, 70, 5, 18.2, 22, -6),
    (252, 71, 6, 17.4, 20, 1),
    (266, 74, 7, 16.4, 18, 4),
    (284, 80, 8, 15.7, 17, 3),
    (303, 87, 10, 13.7, 15, 4),
    (313, 91, 11, 12.6, 14.1, 4),
    (321, 94, 12, 12.7, 14, 4),
    (327, 96, 11, 13.4, 14.5, 4),
    (333, 100, 10, 14.1, 15, 6),
    (345, 106, 8, 15.6, 16.7, 6),
    (359, 112, 6, 15.1, 16.2, 6),
    (375, 118.5, 3, 13.4, 14.6, 6),
    (392, 125, 0, 11, 12, 5),
    (405, 131, -3, 10.2, 10.5, 4),
    (418, 135, -6, 9.6, 10, 3.0),
]
LEG = [
    (463, 43, 7, 42.5, 49, -7),
    (478, 44, 7, 41, 48, -4),
    (493, 45, 6, 40.3, 47, -2),
    (515, 46, 5, 38.4, 44.5, 0),
    (539, 46.7, 3, 34.8, 40, 1),
    (562, 46, 1, 30.6, 35, 2),
    (585, 45, -3, 26.9, 31, 3),
    (601, 44.5, -6, 24.3, 28, 4),
    (617, 44, -8, 23.8, 28, 3),
    (626, 44, -9, 23.7, 27, 1),
    (635, 44.5, -8.5, 23.8, 26.8, 0),
    (644, 45.4, -7, 23.9, 25, 0),
    (656, 47.6, -3, 22.5, 23, 1),
    (670, 51.2, 3, 23.6, 24.7, 0),
    (692, 55.6, 9, 26.6, 27.5, -1),
    (715, 58.5, 13.7, 28, 30, -2),
    (733, 60.5, 15.3, 27.5, 29.9, -2),
    (758, 62.8, 14.8, 24.1, 26.7, -1),
    (788, 65, 12.5, 19.3, 22.7, 0),
    (817, 66.3, 9.8, 15.3, 19, 0),
    (839, 67, 7.4, 14.2, 17.9, 0),
    (856, 67, 6.5, 14.4, 17.8, 0),
    (870, 67, 6.2, 15, 18, 0),
    (884, 67, 7, 15.2, 19, 0),
    (897, 67, 6.3, 14, 19, 0),
    (909, 67, 5.0, 14.6, 20.5, 0),
    (923, 67, -3, 16, 27, 0),
    (934, 67, -8, 16.5, 29, 0),
    (944, 67, -17, 17, 28, 0),
    (955, 67, -32, 18.8, 28, 0),
    (966, 67, -53, 19, 26, 0),
    (975, 67, -59, 16, 21, 0),
]
SIDES = ((1, "L"), (-1, "R"))


def trunk(t, a, bust):
    rx, front, back = np.moveaxis(section(TORSO, t), -1, 0)
    c, s = np.cos(a), np.sin(a)
    x = rx * s
    y = (back - front) / 2 - (front + back) / 2 * c
    # Keep the clavicle, breastbone, lumbar curve and scapulae in the same field
    # used by the fitted outer garment.
    z = np.maximum(c, 0)
    y -= bust * (30 + 9 * bell(abs(x), 29, 17)) * bell(t, 258, 32) * z**1.25
    x *= 1 + 0.045 * bust * bell(t, 257, 23) * z
    y += 1.8 * bell(t, 204 + abs(x) * 0.07, 4) * z - 1.1 * bell(t, 210 + abs(x) * 0.09, 5) * z
    y -= 3.5 * bell(x, 0, 7) * bell(t, 286, 114) * np.maximum(-c, 0)
    return stack(x, y, t)


def foot_axis(points):
    """Turn the toes out progressively, keeping a common pivot inside each boot."""
    x, y, t = np.moveaxis(points, -1, 0)
    a = np.sign(x) * ramp(t, 809, 908) * 0.118
    cx = 67 * np.sign(x)
    return stack(
        cx + (x - cx) * np.cos(a) - (y - 6) * np.sin(a), 6 + (x - cx) * np.sin(a) + (y - 6) * np.cos(a), t
    )


def orient(faces):
    """Propagate winding across a mirrored, sewn cage. An open or multi-edge seam is an error."""
    edges = {}
    adj = [[] for _ in faces]
    for i, f in enumerate(faces):
        for a, b in zip(f, (*f[1:], f[0])):
            key = (min(a, b), max(a, b))
            if key in edges:
                j, forward = edges[key]
                if j is None:
                    raise ValueError("Branch edge has more than two incident faces")
                same = forward == (a < b)
                adj[i].append((j, same))
                adj[j].append((i, same))
                edges[key] = (None, None)
            else:
                edges[key] = (i, a < b)
    if any(i is not None for i, _ in edges.values()):
        raise ValueError("Unbound body seam")
    reverse = {0: False}
    queue = [0]
    for i in queue:
        for j, flip in adj[i]:
            value = reverse[i] ^ flip
            if j not in reverse:
                queue.append(j)
                reverse[j] = value
            elif reverse[j] != value:
                raise ValueError("Non-orientable cage")
    if len(queue) != len(faces):
        raise ValueError("Detached body section")
    return [tuple(reversed(f)) if reverse[i] else tuple(f) for i, f in enumerate(faces)]


class Cage:
    # Carry branch memberships and individual digit weights through the very
    # same subdivision stencils as the positions. Left and right never bleed.
    def __init__(self, cfg):
        self.cfg = cfg
        self.xyz = []
        self.faces = []
        self.refine = []
        self.attributes = []
        self.fingers = {}
        self.nails = {}
        self.landmarks = {}
        self.thigh = {}
        self.attach = {}
        # Control loops and skin coordinates for sewn garments.
        self.pattern = {}
        self.sleeves = {}
        self.trousers = {}
        self.section_indices = {}
        self.transfer = {}

    def add(self, p, branch=-1, value=1.0):
        self.xyz.append(p)
        weights = np.zeros(34)
        if branch >= 0:
            weights[branch] = value
        self.attributes.append(weights)
        return len(self.xyz) - 1

    def bridge(self, r1, r2, refine=False):
        assert len(r1) == len(r2)
        if refine:
            self.refine.extend(range(len(self.faces), len(self.faces) + len(r1)))
        for j in range(len(r1)):
            self.faces.append((r1[j - 1], r1[j], r2[j], r2[j - 1]))

    def torso(self):
        body = self.pattern
        for i, (t, *_) in enumerate(TORSO):
            row = trunk(float(t), angles(32), self.cfg["body"]["bust"])
            for j, pos in enumerate(row):
                k = min(j, 32 - j)
                if 6 < i < 14 and 4 < k < 12:
                    continue
                if 6 <= i <= 14 and 4 <= k <= 12:
                    along = (
                        k - 4
                        if i == 6
                        else 8 + i - 6
                        if k == 12
                        else 16 + 12 - k
                        if i == 14
                        else 32 - (i - 6)
                    )
                    a = (along + 4) * np.pi / 16
                    inside = max(-np.sin(a), 0.0) ** 1.6
                    pos = np.array(
                        [
                            44 + 10 * np.sin(a) + 3.0 * inside,
                            3 - 25 * np.cos(a),
                            217 - 24 * np.sin(a) - 11.5 * inside,
                        ]
                    )
                    pos[0] *= 1 if j < 16 else -1
                if i == len(TORSO) - 1:
                    pos[2] -= 13 * np.sin(j * np.pi / 16) ** 2
                body[i, j] = self.add(pos)
            if i == 0:
                self.faces.append(tuple(body[i, j] for j in range(32)))
            else:
                for j in range(32):
                    if 6 < i <= 14 and (4 <= j < 12 or 20 <= j < 28):
                        continue
                    n = (j + 1) % 32
                    self.faces.append((body[i - 1, j], body[i - 1, n], body[i, n], body[i, j]))
        last = len(TORSO) - 1
        web = [
            self.add([0, y, t])
            for y, t in ((43, 456), (31, 461), (19, 465), (6, 466), (-7, 464), (-20, 461), (-32, 456))
        ]
        self.web = web
        for s, side in SIDES:
            opening = (
                [(6, k) for k in range(4, 12)]
                + [(i, 12) for i in range(6, 14)]
                + [(14, k) for k in range(12, 4, -1)]
                + [(i, 4) for i in range(14, 6, -1)]
            )
            edge = [body[i, (k * s) % 32] for i, k in opening]
            for j in edge:
                self.attributes[j][int(s < 0)] = 0.16
            self.arm(s, side, edge)
            self.thigh[side] = [
                [body[i, (s * k) % 32] for k in range(17)] for i in range(last - 5, last + 1)
            ]
            edge = [body[last, (s * k) % 32] for k in range(17)] + web
            self.leg(s, side, edge)

    def arm(self, s, side, edge):
        self.sleeves[side] = [edge]
        a = angles(32) + np.pi / 4
        sin, cos = np.sin(a), np.cos(a)
        for i, (t, x, y, rx, ry, slope) in enumerate(ARM):
            outer = bell(t, 242, 18) * np.maximum(sin, 0) ** 3
            biceps = bell(t, 277, 24) * np.maximum(cos, 0) ** 3
            elbow = bell(t, 325, 9) * np.maximum(-cos, 0) ** 4
            bone = bell(t, 314, 10) * sin * cos
            strength = self.cfg["body"]["definition"]
            deltoid = np.maximum(sin, 0) ** 2 * (4.15 * bell(t, 235, 24) - 1.09 * bell(t, 259, 12))
            # An oblique triceps plane behind the deltoid, the exposed
            # epicondyles, then the radial sweep into the forearm.
            lateral = np.maximum(sin, 0)
            front = np.maximum(cos, 0)
            rear = np.maximum(-cos, 0)
            mass = 0.46 + 0.54 * strength
            triceps = (0.79 + 1.71 * mass) * bell(t, 279 - 9 * sin, 28)
            extensor = 1.42 * mass * bell(t, 342 + 14 * cos, 18)
            hinge = mass * (1.18 * bell(t, 321 - 6 * sin, 8) - 0.72 * bell(t, 328, 5))
            outer += triceps * lateral**2 + hinge * sin**3 + extensor * lateral**2
            outer -= 0.81 * mass * bell(t, 282, 25) * np.maximum(-sin, 0) ** 3
            plane = triceps * rear**2 - 0.8 * extensor * front**4
            plane += 1.41 * mass * bell(t, 319 + 3 * sin, 7) * front**2
            flexor = np.maximum(-sin, 0) ** 2 * (1.18 * bell(t, 349, 20) - 0.81 * bell(t, 329, 7))
            # The axilla is a short upward notch. Keep its root above and
            # outside the following rib-cage edge as the arm rotates.
            inner = np.maximum(0.0, -sin) ** 1.6
            lift = inner * np.interp(i, [0, 1, 2, 3, 4, 5, 6], [13.0, 12.0, 11.5, 9.5, 7.0, 3.0, 0.0])
            separate = inner * np.interp(i, [0, 1, 2, 4, 7], [3.1, 3.0, 2.7, 1.8, 0.0])
            pts = stack(
                s * (x + rx * sin + outer + 0.8 * bone + strength * (deltoid - flexor) + separate),
                y - ry * cos - (1.1 + 2.2 * strength) * biceps + 1.7 * elbow + plane,
                t + slope * sin - 2.12 * bell(t, 224, 7.5) * np.maximum(0, sin) ** 2 - lift,
            )
            new = [
                self.add(p, int(s < 0), (0.36, 0.53, 0.7, 0.83, 0.93, 0.96)[i] if i < 6 else 1) for p in pts
            ]
            self.bridge(edge, new, refine=i < 8 or 9 <= i <= 14)
            if i == 11:
                self.section_indices["Elbow." + side] = new
            self.sleeves[side].append(new)
            edge = new
        self.hand(s, side, edge)

    def hand(self, s, side, edge):
        grip = self.cfg["body"]["grip"]
        curl = (1 - grip) * np.array(POSES["open"]) + grip * np.array(POSES["relaxed"])
        cage = WeightedHand({"curl": curl, "spread": 0.82 - 0.29 * grip, "opposition": 0.52})
        base = len(self.xyz)
        frame = np.diag([s, 1, -1]) @ rotation([1, -19, 0]) @ rotation([0, 0, 62]) * 112
        offset = [139 * s, -9, 433]
        w = cage.weights(0)
        root = np.asarray(cage.bases["Thumb"])
        start, end, path = cage.groups["Thumb"]
        # Shorten the thumb from the metacarpal and reduce radial abduction.
        thumb = rotation([0, -13, 0]) * 0.82
        cage.verts[start:end] = list((np.array(cage.verts[start:end]) - root) @ thumb.T + root)
        path[:] = (path - root) @ thumb.T + root
        for point, weights in zip(np.asarray(cage.verts) @ frame.T + offset, w):
            j = self.add(point, int(s < 0))
            start = 4 + 15 * int(s < 0)
            self.attributes[j][start : start + 15] = weights[1:]
        boundary = np.array(cage.faces[0]) + base
        # Rotate the seam to follow the hand's pronation without a twist at the wrist.
        options = np.array([np.roll(b, k) for b in (boundary, boundary[::-1]) for k in range(32)])
        distances = ((np.asarray(self.xyz)[options] - np.asarray(self.xyz)[edge]) ** 2).sum(axis=(1, 2))
        self.bridge(edge, options[distances.argmin()].tolist())
        self.faces.extend(tuple(base + j for j in f) for f in cage.faces[1:])
        self.fingers[side] = {k: axes @ frame.T + offset for k, (_, _, axes) in cage.groups.items()}
        self.landmarks["Wrist." + side] = offset
        self.nails[side] = []
        for name, p, d, u, n, r, length in cage.nails:
            basis = frame if name != "Thumb" else frame @ thumb
            scale = np.linalg.norm(basis[:, 0])
            center = (p - root) @ basis.T + root @ frame.T + offset
            axes = np.asarray([d, u, n]) @ basis.T / scale
            self.nails[side].append((name, center, *axes, r * scale, length * scale))
        for k, path in self.fingers[side].items():
            self.landmarks[k + "." + side] = path[-1]

    def fingertips(self, g):
        """Conform each nail to its actual smoothed distal phalanx, even in a curl."""
        mesh = g.pieces["Body.Skin"]
        # Use digit ownership to exclude adjacent fingers from the ray cast.
        owners = np.argmax(self.weights[:, 4:], axis=1) // 3
        distal = np.max(self.weights[:, 4:], axis=1) > 0.3
        sections = [[] for _ in range(10)]
        for face in mesh.faces:
            if distal[face[0]]:
                sections[owners[face[0]]].append(face)
        for j, (_, side) in enumerate(SIDES):
            for i, args in enumerate(self.nails[side]):
                faces = sections[5 * j + i]
                ids = sorted(set(k for f in faces for k in f))
                lookup = {k: n for n, k in enumerate(ids)}
                tree = BVHTree.FromPolygons(
                    mesh.points[ids].tolist(), [tuple(lookup[k] for k in f) for f in faces]
                )
                nail(g.child("Hand." + side), tree, *args, 0.92)

    def leg(self, s, side, edge):
        self.trousers[side] = []
        a = angles(24) - np.pi / 6
        sin, cos = np.sin(a), np.cos(a)
        for i, (t, x, y, rx, ry, slope) in enumerate(LEG):
            # A medial teardrop above the patella, rounded patella, a flatter
            # shin and asymmetric calf heads. Keep a softer plane behind the knee.
            medial = np.maximum(-sin, 0) ** 3
            lateral = np.maximum(sin, 0) ** 3
            front = np.maximum(cos, 0)
            rear = np.maximum(-cos, 0)
            xx = x + rx * sin - 2.0 * medial * bell(t, 607, 17) + 1.7 * lateral * bell(t, 551, 63)
            xx -= 1.6 * medial * bell(t, 708, 33)
            # The patellar facet is wider above the tendon. Let the crest
            # drift laterally into the shin, leaving a softer medial hollow.
            ridge = front**4
            facet = bell(t, 630 + sin * 3, 17) * ridge
            yy = y - ry * cos - 1.68 * facet + 0.89 * bell(t, 651, 11) * front**3
            yy -= 1.55 * bell(t, 704, 58) * front**9 + 1.8 * bell(t, 637, 9) * rear**4
            yy += 2.4 * bell(t, 724, 35) * rear**2 * (0.5 - 0.5 * sin)
            strength = self.cfg["body"]["definition"]
            yy -= strength * (
                1.82 * bell(t, 572 + sin * 16, 41) * front**2
                + 1.07 * bell(t, 633 + sin * 4, 13) * front**5
                - 1.14 * bell(t, 617 + abs(sin) * 10, 10) * front**3
            )
            xx += strength * (
                1.48 * bell(t, 579, 42) * lateral
                - 1.62 * bell(t, 603, 21) * medial
                - 1.16 * bell(t, 643, 7) * medial
                + 1.6 * bell(t, 708, 33) * lateral
            )
            pts = foot_axis(stack(xx * s, yy, t + sin * slope))
            new = [self.add(p, 2 + int(s < 0), 0.62 if i == 0 else 1) for p in pts]
            self.bridge(edge, new, refine=4 <= i <= 18)
            edge = new
            if i == 10:
                self.section_indices["Knee." + side] = new
            if i < 4:
                self.thigh[side].append(new[:17])
                self.trousers[side].append(new)
        self.faces.append(tuple(edge))

    def joint_loops(self, n, smoothed, faces, quads):
        """Insert longitudinal edge samples around rounded limbs without T-junctions.

        Each selected row is a full ring of bridge quads. We retain the
        transverse vertex count and the cage indices used by the clothing.
        The additional rings share Catmull-Clark weights with the studio mesh.
        """
        base = np.cumsum([0] + [len(face) for face in faces[:-1]])
        # Each subdivided corner has the form vertex, outgoing edge,
        # face centre, incoming edge. Reversing winding swaps the two
        # longitudinal edges but keeps them at offsets 1 and 3.
        rows = base[self.refine]
        samples = quads[rows[:, None] + [1, 3], 1]
        used, idx, counts = np.unique(samples, return_inverse=True, return_counts=True)
        if (counts != 2).any():
            raise ValueError("Partial body ring")
        for j, (p, q) in zip(self.refine, (n + idx.reshape(-1, 2)).tolist()):
            a, b, c, d = faces[j]
            faces[j] = (a, b, p, q)
            faces.append((q, p, c, d))
        return np.vstack((smoothed[:n], smoothed[used])), faces

    def finish(self, g):
        self.torso()
        faces = orient(self.faces)
        xyz = np.array(self.xyz)
        attrs = np.array(self.attributes)
        all_data = np.column_stack([xyz, attrs])
        smoothed, quads = subdivide(all_data, faces)
        if g.quality == "studio":
            data, faces = smoothed, quads
        else:
            data, faces = self.joint_loops(len(xyz), smoothed, faces, quads)
        p = data[:, :3]
        self.weights = data[:, 3:]
        # Distribute the load at the upper inner leg. A shared strip of
        # pelvis skin connects both sides. Weighting the adjacent loops
        # fully to different thighs can fold them through each other under
        # a small inward step, especially on shorter legs or wide knees.
        x, y, t = p.T
        seam = ramp(abs(x), 16, 0) * ramp(t, 500, 467)
        self.weights[:, 2:4] *= (1.0 - 0.87 * seam)[:, None]
        self.arms = self.weights[:, 0:2].sum(axis=1)
        self.transfer["Body.Skin"] = (p, self.weights)
        flush = bell(t, 631, 23) * 0.32 + bell(t, 322, 18) * self.arms * 0.29
        flush += 0.12 * self.arms * ramp(t, 431, 498) + 0.08 * bell(t, 207, 14)
        flush += 0.07 * bell(t, 210, 7) * bell(abs(x), 21, 21)
        front = 1 - ramp(y, -32, 0)
        blush = bell(t, 635, 18) * front * bell(abs(x), 44, 23)
        flush += 0.10 * blush + 0.12 * bell(t, 545, 66) * bell(x, 0, 30)
        paint = mix(g.color("skin"), g.color("rose"), flush)
        warm = (
            0.13 * bell(t, 651 + abs(abs(x) - 45) * 0.46, 6) * front
            + 0.09 * bell(t, 326 - (abs(x) - 94) * 0.22, 8) * self.arms * front
        )
        paint *= 1 - warm[:, None] * [0.36, 1.0, 0.83]
        # Warm reflected light and cool cavities on moving anatomy. These marks
        # sit in the skin pigment so they move with the limbs in the GLB, too.
        side = abs(x)
        strength = self.cfg["body"]["definition"]
        knee = np.abs(side - 44)
        calf = bell(t, 696, 52) * bell(side, 61, 12) * front
        crease = bell(t, 621 - 0.68 * knee, 8) * bell(knee, 15, 8) * front
        crease += bell(t, 644 + 0.47 * knee, 8) * bell(knee, 13, 8) * front * 0.61
        crease += bell(t, 251 + 0.55 * (side - 56), 7) * bell(side, 71, 21) * self.arms
        crease += 0.51 * bell(t, 330 + 0.96 * (side - 96), 9) * self.arms
        crease += 0.65 * bell(t, 624 + abs(knee) * 0.53, 10) * bell(knee, 8, 8) * ramp(y, 2, 23)
        bone = 0.36 * bell(t, 626, 10) * bell(knee, 0, 12) * front + 0.57 * calf
        bone += 0.46 * bell(t, 215, 14) * bell(side, 70, 14) * self.arms
        crease += 0.54 * bell(t, 668, 14) * bell(knee, 15, 7) * front
        crease += 0.44 * bell(t, 278 - (side - 77) * 0.84, 8) * bell(side, 78, 15) * self.arms
        highlight = (
            bell(t, 537, 42) * bell(side, 57, 6) * front + bell(t, 720, 58) * bell(side, 69, 7) * front
        )
        highlight += bell(t, 209 - 0.42 * (side - 67), 6) * bell(side, 75, 7) * self.arms * ramp(y, 0, -14)
        highlight += bell(t, 251, 35) * bell(side, 84, 5) * self.arms * ramp(y, 0, -14)
        paint *= 1 + strength * 0.35 * bone[:, None] - strength * crease[:, None] * [0.24, 0.34, 0.32]
        paint += highlight[:, None] * [0.18, 0.14, 0.107] * (0.19 + 0.81 * strength)
        # The deltoid catches a small plane of light. The patella carries
        # a short wedge of reflected light with the crease biased medially.
        outer = ramp(y, 3, -17) * self.arms
        cap = bell(t, 211 - 0.53 * (side - 75), 7.8) * bell(side, 75, 9) * outer
        crease = bell(t, 242 + (side - 61) * 1.08, 6.8) * bell(side, 64, 9.5) * outer
        crease += (
            0.74 * bell(t, 324 + 0.82 * (side - 95), 5) * bell(side, 96, 14) * self.arms * ramp(y, 8, -2)
        )
        crease += 0.74 * bell(t, 636 + (side - 42) * 0.68, 7.6) * bell(side, 30, 6) * front
        crease += 0.58 * bell(t, 646 + (side - 43) * 0.24, 5.7) * bell(side, 43, 11.5) * front
        glint = 0.19 * bell(t, 625 + (side - 45) * 0.44, 7.6) * bell(side, 45, 7.5) * front
        glint += 0.41 * bell(t, 674 + (side - 55) * 3, 32) * bell(side, 54, 5.3) * front
        local = 0.46 + 0.54 * strength
        paint *= 1 - local * crease[:, None] * [0.23, 0.36, 0.35]
        paint += (cap + glint)[:, None] * [0.31, 0.255, 0.211] * local
        # Accents at the creases and knuckles travel with each finger's
        # subdivision weights. They cannot leak onto the neighbouring finger.
        for j, (_, side_name) in enumerate(SIDES):
            for i, axes in enumerate(self.fingers[side_name].values()):
                start = 4 + 15 * j + 3 * i
                owning = self.weights[:, start : start + 3].sum(axis=1)
                sel = owning > 0.08
                a, b = p[sel], owning[sel]
                distal = np.linalg.norm(a[:, None] - axes[None, 1:3], axis=2).min(axis=1)
                tint = b * bell(distal, 3.5, 1.72)
                paint[sel] *= 1 - tint[:, None] * [0.035, 0.145, 0.119]
        g.mesh("Body.Skin", "skin", p, faces, colors=paint)
        for side, s in (("L", 1), ("R", -1)):
            for k, point in (
                ("Shoulder", (66, 4, 214)),
                ("Elbow", (95, 11, 324)),
                ("Hip", (43, 7, 438)),
                ("Knee", (44, -8, 632)),
                ("Ankle", (67, 6, 879)),
            ):
                self.landmarks[k + "." + side] = np.array(point) * [s, 1, 1]
        return self
