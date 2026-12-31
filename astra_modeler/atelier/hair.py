# SPDX-License-Identifier: GPL-3.0-or-later
"""Plan a hairstyle without touching Blender meshes, or sampling colours from a drawing.

Form a crown and parting, establish the masses, then grow secondary locks from
the parent flow. Editable guides live in stable, head-local design coordinates.
"""

import math

import numpy as np

from ..forms import _dense
from ..spec import fingerprint
from .geometry import ramp, unit
from .patterns import FRONT, Patterns
from .settings import RANK

FORMAT = "astra-hair-1"


def root_height(x, y, lift):
    radius = (x / 50) ** 2 + ((y - 5) / 65) ** 2
    return 97 - (63 + lift * 6) * math.sqrt(max(0.06, 1 - radius))


def classify(key):
    if key in FRONT or key.startswith("Bang") or key == "Flick":
        if key in ("Center", "Part", "Sweep") or key.startswith("Bang") and key[-1] in "13":
            return "fringe", "primary"
        return "fringe", "accent" if key in ("Wisp", "Flick") else "secondary"
    if "Comb" in key:
        return "crown", "primary" if key.endswith("0") else "secondary"
    if key.startswith("Fan"):
        return "back", "primary" if int(key[3:]) % 3 != 1 else "secondary"
    if key.startswith("Tail"):
        j = int(key[4:])
        return "tail", "primary" if j in (0, 1, 2) else ("accent" if j == 9 else "secondary")
    if key.endswith(("Flick", "Stray", "3")):
        return "temple", "accent"
    return "temple", "primary" if key.endswith(("Corner", "1")) else "secondary"


def distribute(path, steps):
    path = np.asarray(path)
    center = _dense(path[:, :3], 6)
    width = _dense(path[:, 3:], 6, monotone=True)
    length = np.r_[0, np.cumsum(np.linalg.norm(np.diff(center, axis=0), axis=1))]
    if length[-1] < 0.1:
        raise ValueError("A hair path must have length")
    return np.array(
        [np.interp(steps, length / length[-1], column) for column in np.column_stack((center, width)).T]
    ).T


def fork(parent, side, amount, normal, reach, offset):
    """Peel from inside the parent, tracing the same tangent before separating."""
    # Arc-length sampling avoids adding detail to compressed high-curvature end knots.
    t = np.linspace(0, 1, 7)
    p = distribute(parent, offset + (1.0 - offset) * t)
    size = min(float(max(p[:, 3])), 17.0)
    axis = np.broadcast_to(normal, p[:, :3].shape)
    tangent = unit(np.gradient(p[:, :3], axis=0))
    across = unit(np.cross(tangent, axis))
    for i in range(len(p)):
        if np.linalg.norm(across[i]) < 0.1:
            across[i] = across[i - 1] if i else np.eye(3)[np.argmin(abs(tangent[i]))]
        if i and np.dot(across[i], across[i - 1]) < 0:
            across[i] *= -1
    # A narrow triangular sliver of negative space near the tip.
    ease = ramp(t, 0.14, 0.92)
    spread = p[:, 3] * (0.19 + 0.52 * ease) + size * (0.21 + 0.62 * amount) * ease * (
        0.75 + 0.25 * np.sin(t * 3.14)
    )
    p[:, :3] += side * spread[:, None] * across
    p[:, :3] += axis * (p[:, 4] * (0.26 + 0.47 * np.sin(t * 2.95)) + size * 0.2 * ease)[:, None]
    p[:, :3] += unit(np.mean(tangent[-3:], axis=0)) * (reach * size * amount * ease**1.6)[:, None]
    p[:, 3] = np.array([0.125, 0.26, 0.27, 0.23, 0.17, 0.08, 0]) * size * (0.38 + 0.57 * amount)
    p[:, 4] = np.maximum(0.09, p[:, 3] * 0.58)
    p[-1, 4] = 0
    return p


class Layout(Patterns):
    def __init__(self, settings):
        self.cfg = cfg = settings["hair"]
        self.face = settings["face"]
        self.studio = settings["quality"] == "studio"
        self.jacket = settings.get("outfit", {}).get("sleeve") == "bolero"
        self.overrides = settings["locks"].copy()
        self.annotations = settings.get("lock_style", {})
        self.records = {}
        x0, y0 = cfg["whorl"] * 13, 10
        x1, y1 = 2.7 + cfg["part"] * 14, -34
        self.whorl = [x0, y0, root_height(x0, y0, cfg["lift"])]
        self.part = [x1, y1, root_height(x1, y1, cfg["lift"])]
        self.tie = [1.0, 39.0, 44.0] if cfg["style"] == "tail" else None
        self.braids = {}
        self.outline = settings.get("hair_outline", [])
        self.cut = cfg["construction"] == "contour" and cfg["style"] not in ("free", "braids")
        if self.cut:
            from .coiffure import Coiffure

            Coiffure(self).design()
        elif cfg["style"] != "free":
            if cfg["fringe"] == "sweep":
                self.fringe()
            else:
                self.parted()
            if self.tie:
                self.tail()
            elif cfg["style"] == "braids":
                self.plait()
            else:
                self.loose()
            self.fill()
            if cfg["feather"] > 0.05:
                self.split()
        # Distinguish user-authored additions from overrides of required
        # style sections so the editor can offer safe removal and mirroring.
        self.independent = sorted(self.overrides)
        for k, path in list(self.overrides.items()):
            if k in ("Cap", "Tie", "Slide", "Pin0", "Pin1", "WeaveLTie", "WeaveRTie", "Emblem"):
                raise ValueError("Reserved hairpiece name " + k)
            self.add(k, path, "custom", "secondary", (0, -1, 0), 1, 0, 1.0)
        self.paths = {k: rec["path"] for k, rec in self.records.items()}
        from .budget import automatic

        for name, entry in self.records.items():
            follower = self.annotations.get(name, {}).get("follow")
            if follower:
                if name not in self.independent or automatic(name, cfg["style"]):
                    raise ValueError(name + ": only an independent accessory may follow a master")
                master = self.records.get(follower)
                if (
                    not master
                    or master["parent"]
                    or not (master["segments"] or automatic(follower, cfg["style"]))
                ):
                    raise ValueError(name + ": unavailable master chain " + follower)
                entry["follow"] = follower
                entry["follow_range"] = self.annotations[name].get("follow_range", [0.0, 1.0])
            if entry["weave"] and name not in self.independent:
                raise ValueError("Apply a weave to an independent lock. Copy " + name + " first.")

    def add(self, key, path, zone, rank, facing, detail, turn, palette, parent=None):
        if key in self.records:
            raise ValueError("Duplicate clump " + key)
        manual = key in self.overrides
        p = np.array(self.overrides.pop(key, path), float)
        if np.min(np.linalg.norm(np.diff(p[:, :3], axis=0), axis=1)) < 0.1:
            raise ValueError("Successive hair controls must be distinct: " + key)
        if not np.isfinite(p).all():
            raise ValueError("Check hair controls: " + key)
        style = self.annotations.get(key, {})
        if style.get("segments") and (
            parent
            or (
                self.cfg["style"] != "free"
                and (key.startswith(("Fan", "Tail", "Weave")) or key in ("LTendril", "RTendril"))
            )
        ):
            raise ValueError(key + " already belongs to a bone chain")
        self.records[key] = dict(
            zone=style.get("zone", zone),
            rank=style.get("rank", rank),
            segments=style.get("segments", 0),
            parent=parent,
            weave=style.get("weave", 0),
            path=p.round(5).tolist(),
            facing=np.round(unit(style.get("facing", facing)), 6).tolist(),
            detail=style.get("detail", int(detail)),
            turn=style.get("turn", round(float(turn), 5)),
            palette=style.get("tone", round(float(palette), 5)),
            edited=manual,
        )

    def tuck(self, key, p):
        """Sweep a parting behind an ear. Leave one narrow lock in front."""
        side = np.sign(p[np.argmax(abs(p[:, 0])), 0])
        if self.cfg["tuck"] not in ("both", "left" if side > 0 else "right"):
            return
        row = p[:, 2]
        if key.endswith("Tendril"):
            # A short wisp over the sideburn. Gathered temples have a
            # change of direction just before they pass above the ear.
            tip = np.array(
                [
                    [40, -34, 75, 8, 4.1],
                    [42, -31, 91, 6.1, 4.2],
                    [39, -24, 109, 4.1, 2.7],
                    [38, -22, 123, 2.45, 1.55],
                    [40, -23, 133, 0, 0],
                ]
            )
            tip[:, 0] *= side
            if self.cfg["fringe"] == "sweep":
                p[:2] = [[side * 20, -16, 55, 4.5, 3], [side * 32, -29, 62, 6.5, 4.4]]
            p[-5:] = tip
        elif key.startswith("Temple") or key.endswith(("Corner", "Flick", "Stray", "Nape")):
            transfer = ramp(row, 67, 131)
            p[:, 1] += transfer * np.maximum(0, 18 - p[:, 1])
            p[:, 0] += transfer * (side * 42 - p[:, 0])
            p[:, 2] -= np.maximum(row - 138, 0) * 0.32
            p[:, 3:] *= (1 - 0.24 * transfer)[:, None]
        elif key.startswith("Fan") and key in ("Fan0", "Fan1", "Fan2", "Fan12", "Fan13", "Fan14"):
            amount = ramp(row, 72, 116) * ramp(row, 180, 137)
            p[:, 1] += amount * np.maximum(0, 20 - p[:, 1])
            p[:, 0] += amount * (side * 53 - p[:, 0]) * 0.83
            p[:, 3:] *= (1.0 - 0.23 * amount)[:, None]

    def straight(self, p, label, j):
        """Three main sweeps with narrow breaks and a softer cut at the ends."""
        a = self.cfg["rhythm"]
        depth, flow, tip, lag, weight = (
            {
                "R": [
                    (1.35, -3.5, 7.2, 4.52, 0.78),
                    (-1.26, -15.0, -0.7, 2.2, 1.5),
                    (1.4, -22.0, -12.5, -0.2, 0.75),
                    (-0.54, -30.0, -24.7, -1.6, 1.24),
                    (1.0, -37.0, -39.0, 3.0, 0.89),
                ],
                "L": [
                    (-1.44, 1.45, 10.1, 4.05, 1.36),
                    (3.4, 11.0, 12.3, -6.1, 0.69),
                    (-0.85, 19.0, 17.2, -3.2, 1.18),
                    (0.23, 29.0, 29.4, -4.7, 1.28),
                    (0.9, 39.0, 43.0, 2.0, 0.81),
                ],
            }
        )[label][j]
        # Project the fronts of the layers onto an arch outside the forehead.
        # A thick section narrows continuously for the last quarter of the cut.
        b = np.array([0.0, 0.21, 0.53, 0.81, 1.0, 1.0, 1.0, 1.0]) * (1 - (1 - a) ** 1.64)
        sample = np.array([0, 0.0, 0.0, 0.0, 0.06, 0.31, 0.62, 1.0])
        x = flow + sample * (tip - flow)
        x[:4] += np.array([0, -7.1, -6.0, -3.9]) + self.cfg["part"] * np.array([0, 7, 5, 2])
        x[0:4] = x[0:4] * [0.18, 0.48, 0.84, 0.96]
        fall = 45 + 58 * self.cfg["bangs"] + lag
        heights = np.array(
            [
                38.0,
                43.0,
                56.0,
                70.0,
                70 + 0.32 * (fall - 70),
                70 + 0.62 * (fall - 70),
                70 + 0.84 * (fall - 70),
                fall,
            ]
        )
        weights = np.array([4, 8.2, 8.5, 8.2, 7.55, 6.4, 3.02, 0]) * weight
        z = np.array([2.8, 5.0, 4.97, 4.22, 3.56, 2.22, 0.92, 0.0])
        z *= 0.83 + 0.14 * weight
        y = np.array([-8, -31, -48, -57, -59, -58.85, -58.5, -56.75]) + depth + 0.01145 * x * x
        p[:, 0] = (1 - b) * p[:, 0] + b * x
        p[:, 1] = (1 - b) * p[:, 1] + b * y
        p[4:, 2] = (1 - b[4:]) * p[4:, 2] + b[4:] * heights[4:]
        p[:, 3] = (1 - b) * p[:, 3] + b * weights
        p[:, 4] = (1 - b) * p[:, 4] + b * z
        # Round the transition where the lock starts to leave the skull.
        for _ in range(2):
            p[1:6, :3] += (0.17 * a) * (p[2:7, :3] + p[:5, :3] - 2 * p[1:6, :3])

    def place(self, key, path, facing=(0, -1, 0), detail=1, turn=0, palette=1.0):
        zone, rank = classify(key)
        cfg = self.cfg
        p = np.array(path, float)
        t = np.linspace(0.0, 1.0, len(p))
        row = p[:, 2].copy()
        root = ramp(row, 87, 38) * ramp(t, 0.73, 0.06)
        lift = cfg["lift"]
        rhythm = cfg["rhythm"]
        if zone not in ("tail",):
            # Work from the two landmarks on the actual scalp, with an eased
            # return to the planned silhouette at the cheek and nape.
            shift = cfg["part"] * 14 * ramp(p[:, 1], 12, -35) + cfg["whorl"] * 13 * ramp(p[:, 1], -38, 6)
            height0 = np.maximum(0.065, 1.0 - (p[:, 0] / 50.0) ** 2 - ((p[:, 1] - 5) / 65.0) ** 2)
            p[:, 0] += root * shift
            height1 = np.maximum(0.065, 1.0 - (p[:, 0] / 50.0) ** 2 - ((p[:, 1] - 5) / 65.0) ** 2)
            p[:, 2] += root * (57 * (np.sqrt(height0) - np.sqrt(height1)) - lift * 7)
        if key.startswith("Bang"):
            # Several overlapping wedges, with shared roots and different widths,
            # instead of parallel tubes of equal length.
            side = 1 if key[4] == "L" else -1
            i = int(key[-1])
            change = [0.87, 1.27, 0.86, 1.20, 0.86][i]
            p[:, 3] *= 1 + (change - 1) * rhythm
            p[:, 4] *= 1.0 - 0.22 * rhythm * t
            p[:, 1] -= (1.38 if i in (1, 3) else 0.17) * rhythm * np.sin(t * 2.86)
            p[:, 0] += cfg["part"] * 4.1 * np.sin(t * 2.7) * (1 - t**2)
            p[-3:, 0] += side * rhythm * np.array([0.0, -0.8, (-4.5, -1.5, -4.0, 1.4, 2.3)[i]])
            p[-2:, 2] += (
                rhythm * np.outer([0.35, 1.0], np.array([1.5, -0.22, 2.85, -2.0, 3.7]) + side * 1.15)[:, i]
            )
            p[-2, 3] *= 1.0 - 0.34 * rhythm
            if cfg["fringe"] == "straight":
                p[-1, 0] = 0.58 * p[-2, 0] + 0.42 * p[-1, 0]
                p[-1, 1] = 0.74 * p[-2, 1] + 0.26 * p[-1, 1]
                p[-3, 2] -= 1.70
                p[-2, 2] -= 0.96
                p[-1, 2] += 1.14
                p[-3:, 4] *= 0.72
                self.straight(p, key[4], i)
            p[:, 2] -= cfg["clearance"] * np.maximum(0.0, p[-1, 2] - 108.0) * ramp(t, 0.41, 1.0)
            palette *= 1.0 + rhythm * (0.046 if i in (1, 3) else -0.045)
            turn += side * rhythm * (-8, 9, 5, -14, 6)[i]
        elif zone == "fringe":
            if rank == "primary":
                p[:, 4] *= 1 - 0.10 * rhythm
                p[:, 3] *= 1 + (0.08 * rhythm * np.sin(t * np.pi))
                p[:, 1] -= 1.32 * rhythm * np.sin(t * 2.82)
            elif key in ("Swoop", "Quill", "Wisp", "Arc"):
                p[:, 3] *= 1 - 0.21 * rhythm
                p[:, 1] -= 1.64 * rhythm * np.sin(t * 3.0)
                p[-2:, 0] += (-1.45 if key != "Arc" else 1.4) * rhythm
                turn -= rhythm * 13
            if key in ("Center", "Arc", "Wisp", "Quill"):
                # Keep a deliberate wedge between eyebrow and upper lash.
                # Shorten along the whole path so that the tip does not kink.
                gap = cfg["clearance"]
                bottom = {"Center": 114.0, "Arc": 110.0, "Wisp": 106.0, "Quill": 113.0}[key]
                p[:, 2] -= gap * np.maximum(0.0, p[-1, 2] - bottom) * t**1.45
                p[:, 3:] *= 1.0 - gap * 0.18 * ramp(t, 0.46, 1.0)[:, None]
                if key == "Center":
                    p[:, 0] += gap * ramp(t, 0.43, 1.0) * 4.25
                    p[:, 1] += gap * ramp(t, 0.49, 1.0) * 2.25
        elif zone == "back":
            j = int(key[3:])
            bias = math.sin(j * 2.60 + 0.51)
            p[:, 3] *= 1 + rhythm * (0.18 * bias + 0.06)
            p[:, 4] *= 1 + rhythm * (0.11 * bias - 0.10)
            motion = (0.7 + cfg["length"] * 0.3) * rhythm * ramp(t, 0.4, 1.0)
            p[:, 0] += motion * 10 * np.sin(3.17 * t + j * 1.37)
            p[:, 1] += motion * 3.6 * math.cos(j * 1.65)
            # Haircut silhouette stays short at the outer cheeks, denser at the nape.
            p[:, 2] += motion * (5.4 * bias + 2.3 * math.cos(j * 1.75))
            p[-2:, 3] *= 1 - rhythm * 0.22
            turn += rhythm * bias * 19
            palette *= 1 + rhythm * bias * 0.079
        elif zone == "tail":
            j = int(key[4:])
            if j in (0, 1, 2):
                p[:, 3] *= 1.0 + rhythm * 0.06 * np.sin(t * 3.12)
            elif j != 9:
                p[:, 3] *= 1.0 - rhythm * 0.16
                p[:, 4] *= 1.0 - rhythm * 0.18
            if j > 2:
                bend = 1 if cfg["swing"] >= 0 else -1
                p[:, 0] += bend * rhythm * np.sin(j * 3.6) * 6.0 * ramp(t, 0.5, 1.0)
        elif zone == "temple" and key.endswith("Tendril"):
            p[:, 0] += math.copysign(1.0, p[-1, 0]) * 1.85 * rhythm * np.sin(6.3 * t)
        if zone in ("temple", "back") and cfg["tuck"] != "none":
            self.tuck(key, p)
        if self.jacket:
            # Leave a channel over the stand collar when the actor turns.
            # Overrides enter at add() below and retain the artist's path.
            if zone == "back" and cfg["style"] == "bob":
                p[:, 2] -= 15 * ramp(p[:, 2], 119, 169) * ramp(p[-1, 2], 206, 174)
            if zone == "temple" and p[-1, 2] > 160:
                if p[-1, 1] >= 0:
                    p[:, 1] += ramp(p[:, 2], 118, 173) * np.maximum(0, 74 - p[:, 1])
                else:
                    p[:, 1] -= ramp(p[:, 2], 130, 173) * np.maximum(0, 56 + p[:, 1])
        if zone != "tail" and p[0, 2] < 68:
            # A lateral part can otherwise push a fringe or fan root
            # outside the cap. Seat only the generated root in an inset
            # scalp ellipsoid; an explicit hand-drawn path takes precedence.
            pole = np.array([0.0, 5.0, 97.0])
            radii = np.array([49.0, 64.0, 62.0 + 5.0 * cfg["lift"]])
            delta = p[0, :3] - pole
            r = np.linalg.norm(delta / radii)
            margin = 1.0 - cfg["volume"] * max(p[0, 3:]) / 53.0
            if r > margin:
                p[0, :3] = pole + delta * max(0.82, margin / r)
        self.add(key, p, zone, rank, facing, detail, turn, palette)

    def crown(self):
        """Long combed sections from the front hairline into a gathered knot."""
        if not self.tie:
            return
        x = self.whorl[0]
        part = self.part[0]
        for s, label in ((1, "L"), (-1, "R")):
            for i, span in enumerate((7.8, 21.0, 34.5)):
                path = []
                # Pull the part up and back, converging into the band in
                # the correct direction. Both ends are buried in larger
                # masses. Keep a small lateral offset at the crest.
                for t, width, thick in (
                    (0, 3, 1.9),
                    (0.14, 6.0, 2.9),
                    (0.29, 7.6, 3.65),
                    (0.47, 8.7, 3.9),
                    (0.64, 7.8, 3.4),
                    (0.79, 6.75, 3.3),
                    (0.9, 4.1, 2.4),
                    (1, 0, 0),
                ):
                    u = t + 0.08 * np.sin(t * np.pi)
                    weight = np.sin(np.pi * u)
                    xx = (
                        part * (1 - u) * 0.78
                        + x * weight * (0.39 - 0.08 * i)
                        + s * (2.8 + (span - 2.8) * weight**0.82)
                    )
                    yy = -40 + 81.5 * t + (2.7 * i + s * 1.4) * (1 - t)
                    z = root_height(xx, yy, self.cfg["lift"]) + 0.65 + 4.2 * (2 * t - 1) ** 4
                    path.append((xx, yy, z, width * (0.94 + 0.08 * i), thick))
                self.add(
                    label + "Part" + str(i),
                    path,
                    "crown",
                    "secondary",
                    (0.29 * i * s, -0.02, -1),
                    1,
                    s * (5.0 - 2.0 * i),
                    0.945 + 0.036 * i,
                )

    def fill(self):
        """Bridge the crown to the side masses and describe hair pulled into the knot."""
        cfg = self.cfg
        x, y, z = self.whorl
        self.crown()
        # Two overlapping scalp ridges on each side of the parting.
        px = self.part[0]
        for s, side in ((1, "L"), (-1, "R")):
            for j in range(1 if self.tie else 0, 2 if cfg["style"] in ("tail", "crop") else 1):
                last = [s * 40, -29 + j * 23, 73 + j * 20]
                p = []
                for i, (a, b, r, d) in enumerate(
                    (
                        (2, 8, 1.7, 1.1),
                        (13, -6, 8, 3.5),
                        (25, -16, 10, 4.6),
                        (37, -19, 8, 3.9),
                        (44, -18, 4, 2.7),
                    )
                ):
                    u = i / 4.0
                    xx = s * a + (1 - u) * (x * (1 - u) + px * u * 0.67)
                    yy = b + j * (8 + 12 * u)
                    # Never pull a root through the skull.
                    zz = root_height(xx, yy, cfg["lift"]) + (6, 2.7, 1.8, 1.1, 2)[i]
                    p.append([xx, yy, zz, r, d])
                if j:
                    last = [s * 39, 38, 87]
                if cfg["style"] == "tail":
                    p.extend(
                        [
                            [s * 43, 24 + j * 11, 84 + j * 5, 7, 4],
                            [s * 32, 47, 79 + j * 6, 5, 2.8],
                            [s * 13, 60, 60 + j * 8, 0, 0],
                        ]
                    )
                else:
                    p.append([*last, 0, 0])
                self.add(
                    side + "Crown" + str(j),
                    p,
                    "crown",
                    "secondary",
                    (s * 0.58, -0.53, 0.13),
                    1,
                    s * (4 + j * 10),
                    0.975 - j * 0.08,
                )
            if cfg["style"] in ("crop", "tail"):
                for j in range(3):
                    a = (j + 1) * np.pi / 7
                    end = [[7, 62, 58], [9, 61, 61], [10, 60, 65]][j]
                    scale = (j + 1) * 0.29
                    # Rear fans from the temple and nape converge to the tie, or fall over the nape.
                    p = np.array(
                        [
                            [s * (27 + 7 * j), 8, 55 + 26 * j, 6, 4],
                            [s * (36 + 3 * j), 29, 66 + 26 * j, 10, 5],
                            [s * (33 - j), 48, 68 + 28 * j, 13.0, 6.6],
                            [s * (21 - j * 3.5), 64, 73 + 22 * j, 11, 5.1],
                            [s * 10, 68, 66 + 16 * j, 8.0, 4.4],
                            [s * end[0], end[1], end[2], 0, 0],
                        ],
                        float,
                    )
                    if cfg["style"] == "crop":
                        p = np.array(
                            [
                                [x + s * 3, 7, z + 5, 2.0, 2.0],
                                [x * 0.4 + s * math.sin(a) * 20, 31, 41, 7, 5],
                                [s * math.sin(a) * 36, 50 - 7 * scale, 57, 13, 7],
                                [s * math.sin(a) * 47, 66 - 20 * scale, 93, 16, 8],
                                [s * math.sin(a) * 46, 65 - 23 * scale, 119, 13, 6.7],
                                [s * math.sin(a) * 41, 57 - 21 * scale, 137, 8.1, 4.4],
                                [s * math.sin(a) * 35, 43 - 16 * scale, 154 - 12 * scale, 0, 0],
                            ]
                        )
                    self.add(
                        side + "Back" + str(j),
                        p,
                        "back",
                        "secondary",
                        (s * 0.5, 1.0, 0.0),
                        1,
                        s * (14 + 5 * j),
                        1.03 - j * 0.062,
                    )

    def split(self):
        cfg = self.cfg
        amount = cfg["feather"]
        # (parent, edge, tip extension, arc-length start)
        forks = []
        if cfg["fringe"] == "sweep":
            forks.extend(
                [
                    ("Sweep", -1, 0.58, 0.31),
                    ("Center", 1, -0.46, 0.34),
                    ("Part", 1, 0.48, 0.32),
                    ("Quill", -1, -0.44, 0.20),
                ]
            )
        else:
            forks.extend(
                [
                    ("BangR1", -1, 0.33, 0.56),
                    ("BangL3", -1, 0.05, 0.56),
                    ("TempleR1", -1, 0.58, 0.44),
                    ("TempleL2", 1, 0.77, 0.39),
                ]
            )
        if cfg["style"] in ("bob", "flow"):
            for j in (0, 2, 5, 8, 11, 14):
                forks.append(("Fan" + str(j), 1 if j % 2 else -1, 0.35 + 0.58 * math.sin(j * 2), 0.48))
        elif cfg["style"] == "tail":
            forks.extend(
                [
                    ("Tail0", 1, 0.39, 0.37),
                    ("Tail1", -1, 0.56, 0.46),
                    ("Tail2", 1, 0.31, 0.48),
                    ("Tail4", 1, 0.72, 0.32),
                    ("Tail5", -1, 0.81, 0.25),
                    ("Tail7", 1, 0.48, 0.34),
                ]
            )
        for key, side, reach, t in forks:
            src = self.records[key]
            name = "Tip" + key
            p = fork(src["path"], side, amount, src["facing"], reach, t)
            if key.startswith("Bang"):
                # Short split within the same edge, opening toward the outside.
                parent = distribute(src["path"], np.linspace(t, 1, len(p)))
                p[:, 0] = parent[:, 0] * 0.58 + p[:, 0] * 0.42
                p[:, 1] = parent[:, 1] * 0.52 + p[:, 1] * 0.48
                p[:, 2] = parent[:, 2] + np.linspace(0, 1.8, len(p))
                p[:, 3:] *= 0.78
            if key == "Center":
                p[:, 2] -= cfg["clearance"] * np.linspace(0, 3.25, len(p))
            if np.min(np.linalg.norm(np.diff(p[:, :3], axis=0), axis=1)) < 0.3:
                continue
            self.add(name, p, src["zone"], "accent", src["facing"], 0, src["turn"] * 0.63, 1.02, parent=key)

    def description(self):
        data = dict(
            format=FORMAT,
            settings=self.cfg,
            whorl=self.whorl,
            part=self.part,
            tie=self.tie,
            plait_centers={k: path.round(5).tolist() for k, path in self.braids.items()},
            coordinates="x character left, y back, row down. Each knot adds half width and half thickness before volume.",
            counts={k: sum(r["rank"] == k for r in self.records.values()) for k in RANK},
            clumps=self.records,
        )
        if self.cut:
            data["hair_outline"] = self.outline
        from .budget import planned

        return dict(plan_id=fingerprint(data), budget=planned(self), **data)

    def plait(self):
        """Three time-shifted tracks on a figure eight. The second harmonic
        alternates over and under at each lateral crossing along both guides.
        """
        cfg = self.cfg
        count = cfg["plaits"]
        length = cfg["length"] * 230.0
        for s, side in ((1, "L"), (-1, "R")):
            base = "Weave" + side
            # Pull ribbons of hair behind each ear from the crown and nape.
            for i in range(5):
                angle = 0.22 + i * 0.31
                x, y = math.sin(angle), math.cos(angle)
                path = [
                    [self.whorl[0] + s * 3, self.whorl[1], self.whorl[2] + 6, 3.4, 2.0],
                    [s * (x * 22 + self.whorl[0] * 0.12), 9 + y * 27, 40, 9, 6],
                    [s * x * 39, 9 + y * 48, 61, 13, 7],
                    [s * x * 49, 6 + y * 64, 93, 13, 7.0],
                    [s * (x * 36 + 10), 13 + y * 48, 113 - i * 3, 12, 7.4],
                    [s * (34 + i * 2), 57 - i * 3, 129 - i * 3, 7.7, 5.1],
                    [s * (51 + i), 55 - i * 2, 140 - i, 0, 0],
                ]
                self.add(
                    "Pull" + side + str(i),
                    path,
                    "back",
                    "primary" if i in (0, 3) else "secondary",
                    (s * x, y, -0.18),
                    1,
                    s * 14 * (i - 2),
                    0.91 + 0.075 * math.sin(2.4 * i),
                )
            # Compute the shared rope centre before offsetting the individual strands.
            t = np.linspace(0.0, 1.0, count * 3 + 2)
            phase = (t * min(count * 1.64, length / 14.5) + 0.32) * np.pi / 3
            wave = cfg["swing"]
            spacing = 0.72 + 0.28 * ramp(t, 0.0, 0.31)
            center = np.column_stack(
                [
                    s
                    * (
                        29.0
                        + 9 * ramp(t, 0.0, 0.12)
                        + 50.0 * np.sin(1.99 * t)
                        + 15 * t
                        + 5 * np.sin(6.4 * t + 0.17) * cfg["rhythm"]
                    )
                    + wave * 41.0 * t**1.61,
                    40.0
                    + 41.0 * ramp(t, -0.04, 0.39)
                    + (15.0 + 15 * wave**2) * ramp(t, 0.32, 1.0)
                    + 9 * np.sin(np.pi * t)
                    + 4.3 * np.sin(2 * np.pi * t + s * 0.2),
                    101.0 + t * length,
                ]
            )
            scale = np.clip(length / (count * 23), 0.60, 1.0)
            bundle = (1.0 - 0.31 * t - 0.11 * ramp(t, 0.77, 1)) * spacing * (0.78 + 0.22 * scale)
            bundle *= 1.0 + (cfg["braid_width"] - 1.0) * ramp(t, 0.0, 0.19) * ramp(t, 1, 0.87)
            # The tie is narrower than the repeating section.
            squeeze = 1.0 - 0.8 * ramp(t, 0.89, 1.0) - 0.6 * ramp(t, 0.12, 0.0)
            for j in range(3):
                k = phase + j * 2 * np.pi / 3
                path = center.copy()
                path[:, 0] += s * np.sin(k) * 13.4 * bundle * squeeze
                path[:, 1] += np.sin(2 * k) * 8.4 * bundle * squeeze
                radii = (0.76 + 0.24 * squeeze) * bundle * (12.7 + 2.2 * np.cos(2 * k))
                radii[-1] = 0
                path = np.column_stack((path, radii, radii * 0.85))
                self.add(
                    base + str(j),
                    path,
                    "tail",
                    "primary",
                    (s * 0.53, 1.0, 0.0),
                    1,
                    s * (j - 1) * 12,
                    (1.04, 0.74, 0.92)[j],
                )
            # Average the actual controls, including edits, for the joint chain.
            sampled = np.array(
                [distribute(self.records[base + str(i)]["path"], t)[:, :3] for i in range(3)]
            )
            chain = sampled.mean(axis=0)
            self.braids[side] = chain
            at = chain[-1]
            for j in range(3):
                d = (-1, 1, 0)[j] * s
                end = np.array(
                    [
                        [0, 0, -9, 4, 4],
                        [1 * d, 0, 0, 5.5, 5.5],
                        [d * 4.0, 3.0 * j - 3.0, 10, 6.8, 5.4],
                        [11 * d, 5 * j - 4.0, 19 + 5 * j, 8, 5.1],
                        [11 * d + s * 6, 5 * j - 3, 41 + j * 3, 4.5, 3.3],
                        [d * 7 - s * 3, 3 * j - 9, 51 + 6 * j, 0, 0],
                    ],
                    float,
                )
                end[:, :3] += at
                self.add(
                    base + "End" + str(j),
                    end,
                    "tail",
                    "secondary",
                    (s * 0.45, -1.0, 0.07),
                    1,
                    s * 13 * j,
                    1.0,
                    parent=base + str(j),
                )
