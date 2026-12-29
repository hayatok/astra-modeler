# SPDX-License-Identifier: GPL-3.0-or-later
"""Cut cloth from body edge loops. Keep the source of each vertex through lining and smoothing."""

import numpy as np

from ..character.geometry import angles, stack
from ..character.hands import subdivide
from .body import SIDES, TORSO, orient
from .geometry import bell, ramp, ribbon, stroke, tube, unit
from .tailor import front


class Pattern:
    """Thicken an arbitrary patch of the sewn body cage, including its branches.

    A sleeve and the torso share a ring at the shoulder. The offset cloth is
    never assigned to a bone by spatial proximity. The lining, outer surface
    and piping all retain a location on the original subdivided body.
    """

    def __init__(self, g, cage):
        self.g = g
        self.cage = cage
        self.ids = {}
        self.data = []

    def piece(self, indices, outer, normals, colors, thickness=2.0):
        ids = np.ravel(indices)
        pos, tags = self.cage.transfer["Body.Skin"]
        values = np.broadcast_to(colors, np.shape(outer)).reshape(-1, 3)
        rows = np.column_stack(
            [
                np.reshape(outer, (-1, 3)),
                unit(normals).reshape(-1, 3)
                * np.reshape(np.broadcast_to(thickness, np.shape(outer)[:-1]), (-1, 1)),
                values,
                pos[ids],
                tags[ids],
            ]
        )
        # A diagonal cuff can end several rows before the source ring.
        # Use the true sleeve level at the elbow to avoid rotating its
        # short outside edge through the forearm.
        movable = (rows[:, 12:14].sum(1) > 0.95) & (rows[:, 11] > 260)
        rows[movable, 11] = rows[movable, 2]
        for j, row in zip(ids, rows):
            if j in self.ids:
                raise ValueError("Duplicate vertex in pattern")
            self.ids[j] = len(self.data)
            self.data.append(row)

    def sew(self, name, role):
        outside = np.asarray(self.data)
        inside = outside.copy()
        inside[:, :3] -= inside[:, 3:6]
        inside[:, 6:9] *= [0.64, 0.54, 0.61]
        n = len(outside)
        faces = []
        boundary = {}
        for face in self.cage.faces:
            if not all(j in self.ids for j in face):
                continue
            f = tuple(self.ids[j] for j in face)
            faces.append(f)
            faces.append(tuple(j + n for j in f[::-1]))
            for a, b in zip(f, (*f[1:], f[0])):
                key = min(a, b), max(a, b)
                if key in boundary:
                    del boundary[key]
                else:
                    boundary[key] = a, b
        faces.extend((a, b, b + n, a + n) for a, b in boundary.values())
        self.data, faces = subdivide(np.vstack([outside, inside]), orient(faces))
        p = self.g.mesh(name, role, self.data[:, :3], faces, self.data[:, 6:9])
        self.cage.transfer[p.key] = (self.data[:, 9:12], self.data[:, 12:])

    def seam(self, name, indices, width, *, role="gold", lift=0.3, closed=False, offset=0):
        """Lay a cord through sewn control vertices, carrying their blend weights."""
        rows = self.data[[self.ids[j] for j in indices]]
        path = rows[:, :3] + lift * unit(rows[:, 3:6]) + offset
        p = stroke(self.g, name, role, path, width, closed=closed, n=8, steps=1)
        # Each station has a full ring; keep one binding per station.
        controls = np.repeat(rows, 8, axis=0)
        self.cage.transfer[p.key] = (controls[:, 9:12], controls[:, 12:])


def jacket(g, cage):
    cfg = cage.cfg
    wrinkles = cfg["outfit"]["wrinkles"]
    bust = cfg["body"]["bust"]
    cloth = g.color("jacket")
    lapel = cfg["outfit"]["lapel"]
    length = cfg["outfit"]["hem"]
    jacket = Pattern(g, cage)
    # The front edges follow the collar and sweep around the bust. Cut a
    # shorter hem at the waist and ease out the fabric over the back.
    seam = set(cage.sleeves["L"][0] + cage.sleeves["R"][0])
    keys = [(i, j) for i, j in cage.pattern if 3 <= i <= 19 and j != 0 and cage.pattern[i, j] not in seam]
    i, j = np.array(keys).T
    a = np.minimum(j, 32 - j)
    sign = np.where(j <= 16, 1, -1)
    t = np.array(TORSO, float)[i, 0]
    t -= np.interp(i, [3, 4, 5, 6, 7], [14, 8, 4, 2, 0])
    t += ramp(i, 15, 19) * 30 * (length - 0.5)
    t += ramp(i, 17, 19) * (6.1 * bell(a, 1, 2.2) - 6.4 * bell(a, 8, 4.2))
    k = np.interp(
        t,
        [166, 181, 192, 201, 205, 212, 227, 253, 278, 301],
        [0.75, 0.66, 0.55, 0.39, 0.403, 0.51, 0.635, 0.716, 0.74, 0.689],
    )
    k = k + (np.pi / 2 - k) * np.clip((a - 1) / 7, 0, 1)
    k = np.where(a < 8, k, a * np.pi / 16) * sign
    sn, cs = np.sin(k), np.cos(k)
    opening = np.maximum(cs, 0) * bell(a, 1, 1.67)
    ease = (
        4.5
        + 5.8 * ramp(t, 193, 166)
        + 2.6 * opening
        + 2.8 * ramp(t, 269, 295)
        + 1.6 * bell(t, 271, 29) * np.maximum(-cs, 0) ** 3
    )
    p = front(t, k, bust, ease, wrinkles * 0.47)
    # A flared stand with pointed front lapels and a diagonal waistline.
    p[:, 0] += sign * opening * (4.9 * ramp(t, 187, 165) + 1.8 * bell(t, 199, 6))
    p[:, 1] -= opening * 3.85 * bell(t, 199, 9)
    p[:, 2] -= bell(t, 192, 8) * bell(a, 8, 4) * 2.9
    # Turn the collar back at the throat. Vary the flare independently
    # of the body so the lapel breaks light even in a plain material.
    wing = bell(a, 1, 2.82) * lapel
    p[:, 0] += sign * wing * (7.4 * ramp(t, 185, 166) - 9.6 * bell(t, 198, 10.8))
    p[:, 1] -= wing * (4.7 * ramp(t, 188, 167) + 4.9 * bell(t, 193, 11))
    p[:, 2] -= wing * 7.1 * ramp(t, 188, 167)
    n = stack(sn, -cs, -0.66 * bell(t, 191, 10))
    shade = 1 - 0.13 * bell(a, 1, 1.5) - 0.14 * bell(t, 289, 5) - 0.08 * bell(a, 16, 0.8)
    bias = 1.35 * bell(t, 218 + 6.5 * a, 5.4) - 0.71 * bell(t, 224 + 6.5 * a, 6.1)
    shade += 0.18 * bias * bell(a, 4, 2) - 0.26 * wing * bell(t, 187, 10)
    jacket.piece([cage.pattern[q] for q in keys], p, n, cloth * shade[:, None])
    for s, side in SIDES:
        # Rotate the slope of each cross-section through the armhole. The
        # lining shares the turn, including the notch at the axilla.
        ids = np.array(cage.sleeves[side][:12])
        xyz = np.asarray(cage.xyz)[ids]
        k = angles(32)[None, :] + np.pi / 4
        v = np.arange(len(ids))[:, None]
        sn, cs = np.sin(k), np.cos(k)
        outer = np.maximum(sn, 0)
        high = ramp(v, 7, 0)
        inward = np.maximum(-sn, 0)
        turn = np.clip((v - 2.5) * 0.43, -1.34, 1.53)
        n = unit(
            stack(
                s * (outer * (1 - 0.73 * high) - inward * np.sin(turn)),
                -cs,
                -outer * (high + 0.31 * (1 - high)) + inward * (np.cos(turn) + 0.22),
            )
        )
        extra = 5.5 + high * 1.9 + ramp(v, 8, 10) * 2.52 + ramp(v, 10, 11) * 2.91
        extra = extra + 0.65 * np.sin(3 * k + 1.3 * v) * ramp(v, 4, 8)
        elbow = 8.56 - 0.93 * cs - 0.43 * np.sin(2 * k)
        fold = bell(v, elbow, 0.71) - 0.63 * bell(v, elbow + 1, 0.58)
        extra += wrinkles * (2.66 * fold + bell(v, 11, 1.9) * np.sin(4 * k + 1.3))
        p = xyz + n * extra[..., None]
        # Spread the underarm bridge evenly between adjacent stations.
        p[:, :, 0] += s * (
            inward * 7.0 * ramp(v, 3, 0) + cs**2 * 6.6 * ramp(v, 4, 0) * ramp(sn, 0.48, -0.5)
        )
        p[:, :, 2] += inward**2 * (7.4 * ramp(v, 6, 0) + 1.85 * bell(v, 4, 1.68))
        p[:, :, 1] -= cs * 5.9 * ramp(v, 4, 0) * ramp(sn, 0.2, -0.47)
        p[:, :, 0] += s * (0.54 * outer + 1.47 * bell(v, 5, 3.7)) * ramp(v, 0, 3)
        p[:, :, 2] -= ramp(v, 7, 11) * (15 * outer**9 + 11.2 * sn + 11.4 * np.maximum(cs, 0) ** 4)
        # The outside of a broad, short arm closes into a tighter V.
        # Tailor the cuff to that bend, keeping the inner hem long.
        shorter = 13.5 * ramp(cfg["body"]["arms"] / cfg["body"]["reach"], 1.07, 1.34)
        p[:, :, 2] -= shorter * ramp(v, 7, 11) * outer**2
        shade = 1 + 0.17 * wrinkles * fold - 0.12 * bell(v, 1, 0.96) - 0.12 * bell(v, 11, 0.74)
        shade += 0.052 * np.sin(4 * k + 0.5 * v) * ramp(v, 8, 13)
        # Shade the compression creases as well as displacing their ridges.
        notch = bell(v, 6.3 - 1.72 * sn, 0.58) - 0.65 * bell(v, 6.96 - 1.7 * sn, 0.6)
        shade -= (0.38 * notch * cs**3 + 0.17 * bell(v, 2, 0.58)) * wrinkles
        shade -= 0.42 * bell(v, 8.98 - 0.82 * np.cos(2 * k), 0.61) * cs**2
        p += n * (0.94 * notch * cs**2 * wrinkles)[..., None]
        jacket.piece(ids, p, n, cloth * shade[..., None], 2.4)
    jacket.sew("Uniform.Bolero", "jacket")

    for s, side in SIDES:
        edge = [cage.pattern[i, s % 32] for i in range(3, 20)]
        jacket.seam("Uniform.Opening." + side, edge, 1.92)
        rows = np.array(cage.sleeves[side])
        jacket.seam("Arm." + side + ".Turnback", rows[11], 1.88, closed=True)
        jacket.seam("Arm." + side + ".Lapel", rows[9], 0.85, role="thread", closed=True)
        jacket.seam("Arm." + side + ".Shoulder", rows[1], 0.66, role="thread", closed=True, lift=0.13)
        dart = [cage.pattern[i, 2 * s % 32] for i in range(9, 19)]
        jacket.seam(
            "Uniform.Roll." + side,
            dart,
            [0.12, 0.53, 0.65, 0.6, 0.48, 0.36, 0.26, 0.18, 0.15, 0.12],
            role="thread",
        )
        flick = [cage.pattern[i, j * s % 32] for i, j in ((8, 1), (9, 2), (10, 3), (11, 3))]
        jacket.seam("Uniform.Flap." + side, flick, [1.71, 1.53, 1.02, 0.14], lift=0.83)
        # Nested chevrons are grown from the shoulder rings themselves.
        for layer in range(2):
            contour = [(7, -7), (6, -7), (5, -7), (4, -6), (3, -4), (3, -2), (4, 0), (5, 1), (6, 2)]
            ids = [rows[h + layer, (j + 4) % 32] for h, j in contour]
            widths = np.interp(
                np.linspace(-1, 1, len(ids)), [-1, -0.65, 0, 0.65, 1], [0.28, 1.4, 2, 1.4, 0.28]
            )
            jacket.seam(f"Arm.{side}.Galloon{layer}", ids, widths * (1.24 - 0.52 * layer), lift=0.6)
    for i, title in ((3, "Stand"), (19, "JacketHem")):
        jacket.seam("Uniform." + title, [cage.pattern[i, j] for j in range(1, 32)], 1.72)


def trousers(g, cage, belt):
    """One shaped short with a central gusset. Released gathers run into two turned cuffs."""
    from .tailor import badge

    cloth = g.color("tights")
    pants = Pattern(g, cage)
    keys = [(i, j) for i, j in cage.pattern if i >= 23]
    ids = [cage.pattern[k] for k in keys]
    xyz = np.asarray(cage.xyz)
    p = xyz[ids].copy()
    x, y, t = p.copy().T
    normal = unit(stack(x / 86, (y - 4) / 54, ramp(t, 424, 455) * 0.67 * bell(x, 0, 21)))
    # Diagonal drags of tension terminate at the seat seams.
    line = 445.2 - 0.28 * abs(x)
    d = bell(t, line - 5, 5.2) - 0.65 * bell(t, line + 4.8, 6.3)
    d *= bell(abs(x), 36, 28) * cage.cfg["outfit"]["wrinkles"]
    shade = 1 + 0.33 * d - 0.12 * bell(x, 0, 5) * ramp(t, 390, 441) - 0.15 * bell(t, 356, 23)
    p += normal * (3.3 + 2.3 * d + 1.44 * bell(t, 448, 18))[:, None]
    pants.piece(ids, p, normal, cloth * shade[:, None], 1.44)
    p = xyz[cage.web]
    n = unit(stack(0, p[:, 1] / 54, 1))
    pants.piece(cage.web, p + 2.6 * n, n, cloth * 0.59, 0.78)
    for s, side in SIDES:
        rows = np.array(cage.trousers[side][:2])
        p = xyz[rows].copy()
        a = angles(24) - np.pi / 6
        sn, cs = np.sin(a), np.cos(a)
        inner = np.maximum(-sn, 0)
        support = np.array([[1.0], [0.0]])
        n = unit(stack(s * sn * (1 - 0.84 * inner * support), -cs, (0.15 + 1.78 * support) * inner**3))
        room = 4.4 - (3.05 - 1.52 * support) * inner**3
        p += n * room[..., None]
        pants.piece(rows, p, np.broadcast_to(n, p.shape), cloth * 0.91, np.minimum(room * 0.22, 1.16))
    pants.sew("Shorts.Pants", "tights")
    pants.seam("Shorts.Fly", [cage.pattern[i, 0] for i in range(23, 29)], 0.81, role="ink")
    a = angles(48)
    axis = stack(np.sin(a), -np.cos(a), 0.0)
    for s, side in SIDES:

        def edge(*pairs):
            return [cage.pattern[i, s * j % 32] for i, j in pairs]

        dart = edge(*[(i, 3) for i in range(23, 30)]) + [cage.trousers[side][0][3]]
        pants.seam("Shorts.Dart." + side, dart, 0.65, role="dark")
        pocket = edge((23, 3), (24, 4), (25, 5), (26, 7), (26, 8))
        pants.seam("Shorts.Pocket." + side, pocket, 1.73, lift=0.47)
        pants.seam("Shorts.Jet." + side, edge((24, 14), (24, 13), (24, 12), (24, 11)), 1.65, lift=0.45)
        pants.seam(
            "Shorts.Stitch." + side,
            edge((24, 14), (25, 14), (26, 14), (27, 13), (27, 12), (26, 11), (25, 11), (24, 11)),
            0.64,
            role="dark",
        )
        for index, station in enumerate((4, 14, 20)):
            j = (s * station + np.linspace(-1.0, 1.0, 3, dtype=int)) % 48
            tab = belt[:, j] + axis[j] * 3.7
            tab[..., 2] += np.array([-1, 0, 0, 0, 1])[:, None]
            ribbon(g, f"Shorts.Loop{index}." + side, "enamel", tab, tab - axis[j] * 3.9)
        jewel = belt[2, s * 3] + [s * -2, -2.7, 0]
        badge(g, "Shorts.Rivet." + side, jewel, 4.21, turn=s * 19)
        # Roll over both edges of the hem. Reduce its thickness near the
        # inside of the thigh, where two uniform offsets would touch.
        roll = tube(
            [
                [464, 44.2, 6.8, 45.7, 51.8],
                [465.4, 44.2, 6.9, 48, 54.4],
                [467, 44.3, 7, 48.8, 54.7],
                [478, 44.7, 7, 48.4, 54.4],
                [486, 45, 6.8, 47.6, 54],
                [487.5, 45, 6.8, 47.1, 53.6],
                [488, 45, 6.8, 44.2, 50.7],
            ],
            48,
        )
        roll[:, :, 0] += 6.1 * np.maximum(-np.sin(a), 0) ** 2
        roll[:, :, 2] += 4.86 * (1 - np.maximum(np.sin(a), 0))
        roll[:, :, 0] *= s
        g.rings("Shorts.Hem." + side, "lining", roll, closed=True)
        for k in (1, 5):
            # Place suffix side last for the thigh owner.
            stroke(g, f"Shorts.Welt{k}." + side, "dark", roll[k], 0.78, closed=True)
        stud = roll[3, 7] + [s * 1.2, -1.0, 0]
        g.oval("Shorts.Stud." + side, "gold", stud, [3.33, 3.82, 4.14], n=12)
