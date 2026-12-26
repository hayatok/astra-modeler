# SPDX-License-Identifier: GPL-3.0-or-later
"""An articulated cage with shared webs. Subdivision keeps the skin in one connected component."""

import numpy as np
from mathutils.bvhtree import BVHTree

from ..scene import unit
from ..spec import boolean_flags, keys, vector
from .geometry import angles, mix, param, rotation

POSES = {
    "relaxed": [0.29, 0.21, 0.33, 0.43, 0.52],
    "open": [0.12, 0.045, 0.055, 0.071, 0.118],
    "point": [0.28, 0.018, 0.76, 0.83, 0.85],
    "grace": [0.24, 0.32, 0.12, 0.34, 0.58],
    "cup": [0.46, 0.57, 0.64, 0.68, 0.69],
}
NAMES = ("Thumb", "Index", "Middle", "Ring", "Little")


def _rectangle(w, h):
    return (
        [(i, 0) for i in range(w)]
        + [(w, j) for j in range(h)]
        + [(w - i, h) for i in range(w)]
        + [(0, h - j) for j in range(h)]
    )


def _average(points, group, n):
    return np.column_stack([np.bincount(group, x, minlength=n) for x in points.T])


def subdivide(points, faces):
    """Catmull-Clark on a closed cage. The first pass also converts pole/ngon caps to quads."""
    n = len(points)
    loops = np.fromiter((len(f) for f in faces), np.int32)
    ix = np.repeat(np.arange(len(faces)), loops)
    a = np.concatenate(faces)
    b = np.roll(a, -1)
    stops = np.cumsum(loops) - 1
    b[stops] = a[stops + 1 - loops]
    edges = np.column_stack((a, b))
    sorted_edges = np.sort(edges, axis=1)
    pairs, inv, count = np.unique(sorted_edges, axis=0, return_inverse=True, return_counts=True)
    inv = inv.ravel()
    if not np.all(count == 2):
        raise ValueError("Open hand cage")
    face_points = _average(points[a], ix, len(faces)) / loops[:, None]
    adj = face_points[ix]
    edge_points = (points[pairs].sum(1) + _average(adj, inv, len(pairs))) / 4
    degree = np.bincount(a, minlength=n)[:, None]
    if np.any(degree < 3):
        raise ValueError("Loose hand cage vertex")
    base = (_average(adj + points[a] + points[b], a, n) / degree + (degree - 3) * points) / degree
    prev = np.roll(inv, 1)
    prev[stops + 1 - loops] = inv[stops]
    return (
        np.concatenate((base, edge_points, face_points)),
        np.column_stack((a, n + inv, n + len(pairs) + ix, n + prev)),
    )


class Cage:
    def __init__(self, curl, spread, opposition, landmarks=False):
        self.landmarks = landmarks
        self.verts = []
        self.faces = []
        self.curl = curl
        self.spread = spread
        self.opposition = opposition
        self.nails = []
        self.tips = {}
        self.bases = {}
        self.joints = []
        self.creases = []

    def add(self, co):
        self.verts.append(np.asarray(co))
        return len(self.verts) - 1

    def bridge(self, start, end):
        for i in range(len(start)):
            self.faces.append((start[i - 1], end[i - 1], end[i], start[i]))

    def palm(self):
        # Wrist to MCP. The opening on the radial side spans rows 2..5.
        rows = [
            (0.076, 0.098, 0.080, 0.007),
            (0.022, 0.107, 0.081, 0.006),
            (-0.046, 0.122, 0.083, 0.004),
            (-0.114, 0.147, 0.083, 0.004),
            (-0.172, 0.161, 0.078, 0.003),
            (-0.227, 0.169, 0.071, 0.001),
            (-0.282, 0.174, 0.059, 0.0),
            (-0.322, 0.171, 0.045, -0.001),
        ]
        grid = {}
        for k, (z, w, d, dy) in enumerate(rows):
            last = k == len(rows) - 1
            for i in range(13):
                for j in range(5):
                    if i not in (0, 12) and j not in (0, 4) and not (last and i % 3 == 0):
                        continue
                    if i == 0 and 2 < k < 5 and j not in (0, 4):
                        continue
                    h = i / 6 - 1
                    v = j / 2 - 1
                    u = h
                    if k < 6 and j in (0, 4):
                        u *= 0.841 + 0.119 * k / 5
                    if k == 6 and j in (0, 4):
                        u *= 0.974
                    arch = np.exp(-(((k - 4) / 2.15) ** 2))
                    thickness = 1 - 0.21 * abs(h) ** 3
                    thenar = 0.020 * arch * np.exp(-(((h + 0.62) / 0.38) ** 2))
                    cupping = 0.012 * h**2 + 0.022 * h**2 * (k / 7) ** 3
                    y = dy + d * v * thickness + cupping + thenar * max(v, 0)
                    zz = z + (k / 7) ** 4 * (0.038 * h * h + 0.014 * h)
                    grid[k, i, j] = self.add([w * u, y, zz])
        section = _rectangle(12, 4)
        self.faces.append(tuple(grid[0, i, j] for i, j in section))
        for k in range(7):
            for t, (i, j) in enumerate(section):
                ii, jj = section[t - 1]
                if ii == i == 0 and 2 <= k < 5:
                    continue
                self.faces.append((grid[k, ii, jj], grid[k + 1, ii, jj], grid[k + 1, i, j], grid[k, i, j]))
        thumb = [grid[2 + k, 0, j] for k, j in _rectangle(3, 4)]
        self.finger(0, thumb)
        for j in range(4):
            boundary = [grid[7, 3 * j + i, k] for i, k in _rectangle(3, 4)]
            self.finger(j + 1, boundary)

    def finger(self, index, base):
        pts = np.array([self.verts[i] for i in base])
        root = pts.mean(0)
        curl = self.curl[index]
        name = NAMES[index]
        self.bases[name] = root
        # Each phalanx gets its own tangent. The rings at a joint bisect the adjacent tangents.
        if not index:
            length = 0.310
            radius = 0.047
            abduct = np.radians(54 - 14 * self.spread + 6 * curl)
            lateral = np.radians(14 + 25 * self.opposition)
            r = rotation([0, 0, -float(np.degrees(lateral))]) @ rotation(
                [0, 90 - float(np.degrees(abduct)), 0]
            )
            # Rightward v is the palmar side of the thumb.
            u0, v0 = r[:, 0], r[:, 1]
            rotations = np.radians([6 + 9 * curl, 13 + 39 * curl, 15 + 74 * curl])
            split = [0.46, 0.735]
            depth = 0.95
        else:
            length = (0.383, 0.42, 0.389, 0.320)[index - 1]
            radius = (0.039, 0.040, 0.038, 0.033)[index - 1]
            tilt = np.radians((-10.8, -3.3, 4.4, 14.0)[index - 1] * self.spread)
            u0, v0 = np.array([np.cos(tilt), 0, np.sin(tilt)]), np.array([0.0, 1.0, 0.0])
            rotations = np.radians(np.array([29, 101, 148]) * curl + [0.8, 1.0, 1.7])
            split = [0.469, 0.763]
            depth = 1.075
        d0 = np.cross(v0, u0)
        u0 = unit(u0)

        def axes(bend):
            t = np.cos(bend) * d0 + np.sin(bend) * v0
            v = np.cos(bend) * v0 - np.sin(bend) * d0
            return t, u0, v

        d, u, v = axes(rotations[0])
        if not index:
            # Aim the first thumb ring between the opening and the metacarpal.
            correction = np.array([-0.054, 0.004, 0.025])
        else:
            correction = np.array([(0.002, 0.0, -0.002, -0.006)[index - 1], -0.006, 0.0])
        joint = [root + correction]
        for a, b, bend in zip([0, *split], [*split, 1.0], rotations):
            joint.append(joint[-1] + length * (b - a) * axes(bend)[0])
        self.joints.extend(joint[1:-1])
        if self.landmarks:
            self.tips[name] = joint[-1]
            return

        def center(t):
            k = int(t >= split[0]) + int(t >= split[1])
            p = joint[k] + length * (t - [0, *split][k]) * axes(rotations[k])[0]
            bend = rotations[k]
            for i, f in enumerate(split):
                if abs(t - f) < 0.08:
                    alpha = 0.5 + 0.5 * (t - f) / 0.08
                    bend = rotations[i] * (1 - alpha) + rotations[i + 1] * alpha
            return p, axes(bend)

        circle = np.array([[i / 1.5 - 1, j / 2 - 1] for i, j in _rectangle(3, 4)])
        circle = unit(circle)
        w = radius
        samples = [
            (0.095, 1.02),
            (0.198, 1.00),
            (0.33, 0.915),
            (split[0] - 0.064, 0.924),
            (split[0], 0.995),
            (split[0] + 0.062, 0.937),
            (0.612, 0.859),
            (split[1] - 0.053, 0.833),
            (split[1], 0.87),
            (split[1] + 0.043, 0.841),
            (0.854, 0.798),
            (0.911, 0.749),
            (0.962, 0.634),
            (0.99, 0.396),
        ]
        for t, r in samples:
            p, (d, u, v) = center(t)
            ring = []
            for si, co in circle:
                point = p + w * r * (u * si + v * co * depth * (1 + 0.07 * co))
                ring.append(self.add(point))
            self.bridge(base, ring)
            base = ring
        self.faces.append(tuple(reversed(base)))
        self.tips[name] = center(1)[0]
        p, (d, u, v) = center(0.893)
        self.nails.append((name, p, d, u, -v, w, length))
        for t in split:
            p, (d, u, v) = center(t)
            self.creases.append((p, d, u, v, w))

    def surface(self, passes):
        self.palm()
        points = np.array(self.verts)
        faces = self.faces
        for _ in range(passes):
            points, faces = subdivide(points, faces)
        return points, faces.tolist()


def nail(g, tree, name, center, d, u, out, w, length, size):
    # Project every ring to the *subdivided* distal surface so the plate follows the real fingertip.
    n = g.q(16, 28)
    theta = angles(n)
    a, b = np.cos(theta), np.sin(theta)
    across = np.sign(a) * abs(a) ** 0.78
    forward = np.sign(b) * abs(b) ** 0.80
    if np.dot(np.cross(u, d), out) < 0:
        forward = -forward
    offset = (
        w * 0.565 * size * across[:, None] * u + min(0.084 * length, 0.86 * w) * size * forward[:, None] * d
    )
    rows = []
    for radius in np.linspace(1, 0, g.q(5, 8)):
        row = []
        for q in center + offset * radius:
            p, _, _, dist = tree.ray_cast(q + out * w * 1.35, -out, 2.2 * w)
            if p is None or dist > 1.40 * w:
                raise ValueError(name + ": nail misses the distal surface. Reduce spread or nail size.")
            row.append(np.asarray(p) + out * w * (0.134 - 0.103 * radius * radius))
        rows.append(np.array(row))
    base = rows[0] - out * w * 0.119
    grid = np.concatenate(([np.broadcast_to(base.mean(0), base.shape), base], rows))
    progress = (grid - center) @ d / w
    paint = mix(g.color("nail"), g.color("sclera"), 0.52 * np.clip((progress - 0.38) * 3.5, 0, 1))
    paint = mix(paint, g.color("skin"), 0.28 * np.exp(-(((progress + 0.60) / 0.172) ** 2)))
    g.rings("Nail." + name, "nail", grid, pivot=center, colors=paint)


def hand(g, spec):
    keys(spec, ("pose", "curl", "spread", "opposition", "nails", "nail_size"), location="hand")
    boolean_flags(spec, "nails")
    pose = spec.get("pose", "relaxed")
    if pose not in POSES:
        raise ValueError("Use a hand pose: " + ", ".join(POSES))
    curl = vector(spec.get("curl", POSES[pose]), 5, "finger curls")
    if not all(0 <= v <= 1 for v in curl):
        raise ValueError("Use thumb to little finger curls between 0 and 1")
    cage = Cage(curl, param(spec, "spread", 0.72, 0.19, 1.5), param(spec, "opposition", 0.49, 0, 1))
    points, faces = cage.surface(g.q(1, 2))
    hue = np.zeros(len(points))
    for location in cage.joints:
        hue += 0.11 * np.exp(-np.sum((points - location) ** 2, axis=1) / 0.0039)
    # Local skin variation around the extensor tendons and joint folds.
    x, y, z = points.T.copy()
    dorsal = np.clip((-y - 0.012) / 0.035, 0, 1) * np.exp(-(((z + 0.20) / 0.125) ** 4))
    volar = np.clip((y - 0.04) / 0.033, 0, 1) * np.exp(-(((z + 0.182) / 0.129) ** 4))
    for name in NAMES[1:]:
        bx = cage.bases[name][0]
        stripe = x - bx * (0.52 - 0.48 * z / 0.32)
        points[:, 1] -= 0.0048 * dorsal * np.exp(-((stripe / 0.021) ** 2))
    curve = x + 0.021 + 1.3 * (z + 0.094) ** 2
    depth = np.exp(-((curve / 0.019) ** 2))
    points[:, 1] += volar * (0.012 * np.exp(-(((curve + 0.056) / 0.065) ** 2)) - 0.008 * depth)
    hue += 0.155 * volar * depth
    for p, d, u, v, w in cage.creases:
        rel = points - p
        x, q, z = rel @ u / w, rel @ v / w, rel @ d / w
        close = np.exp(-(0.8 * x * x + (z / 0.29) ** 2))
        shade = close * np.clip(np.abs(q) * 1.74 - 0.8, 0, 1) * np.exp(-((q / 1.31) ** 8))
        points -= 0.055 * w * (shade * q)[:, None] * v
        hue += 0.24 * shade
    for key, p in cage.tips.items():
        g.pin(key + ".Tip", p, "Skin")
        g.pin(key + ".Base", cage.bases[key], "Skin")
        hue += 0.31 * np.exp(-np.sum((points - p) ** 2, axis=1) / 0.003)
    g.mesh("Skin", "skin", points, faces, colors=mix(g.color("skin"), g.color("rose"), hue))
    g.pin("Wrist", [0, 0, 0], "Skin")
    size = param(spec, "nail_size", 1, 0.66, 1.12)
    if spec.get("nails", True):
        tree = BVHTree.FromPolygons(points.tolist(), faces)
        for args in cage.nails:
            nail(g, tree, *args, size)


WRIST_BOUNDS = np.asarray([[1.05, -0.42, 5.42], [1.62, 0.44, 5.98]])


def wrist(sign, at=None):
    x, y, z = vector([1.30, -0.037, 5.739] if at is None else at)
    if np.any([x, y, z] < WRIST_BOUNDS[0]) or np.any([x, y, z] > WRIST_BOUNDS[1]):
        raise ValueError("Figure wrist is outside the fitted sleeve range")
    return [sign * x, y, z]


def placement(g, kind, side, options):
    """Pose at the wrist without scaling the distance from the body."""
    sign = 1 if side == "L" else -1
    turn = vector(options.pop("turn", [0, 0, 0]))
    size = param(options, "size", 1, 0.78, 1.22)
    options.pop("size", None)
    at = (
        wrist(sign, options.pop("wrist", None))
        if kind == "figure"
        else [0.41 * sign, 0, 0]
        if kind == "hands"
        else [0, 0, 0]
    )
    basis = rotation([-4, -22, 0]) @ rotation([0, 0, 80]) if kind == "figure" else np.eye(3)
    return g.child("Hand." + side, at=at, scale=[sign, 1, 1]).child(
        basis=basis @ rotation(turn), scale=size
    )


def merge_hand(original, changes):
    if not isinstance(changes, dict):
        raise ValueError("Give each hand its own settings")
    merged = {**original, **changes}
    if "pose" in changes and "curl" not in changes:
        merged.pop("curl", None)
    return merged


def hand_options(settings, side):
    common = {k: v for k, v in settings.items() if k not in ("L", "R")}
    return merge_hand(common, settings.get(side, {}))


def make_hands(g, spec, kind):
    if kind == "hand":
        rule = spec.get("hand", {}).copy()
        side = rule.pop("side", "L")
        if side not in ("L", "R"):
            raise ValueError("Hand side must be L or R (character's left or right)")
        hand(placement(g, kind, side, rule), rule)
        return
    settings = spec.get("hands", {})
    keys(
        settings,
        ("L", "R", "pose", "spread", "opposition", "nails", "nail_size", "curl", "turn", "size", "wrist"),
        location="hands",
    )
    for side in "LR":
        rule = hand_options(settings, side)
        hand(placement(g, kind, side, rule), rule)
