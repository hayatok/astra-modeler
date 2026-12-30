# SPDX-License-Identifier: GPL-3.0-or-later
"""Sculpt orbital support and the articulated oral vestibule in head space."""

import numpy as np

from ..character.geometry import stack
from .geometry import bell, ramp, ribbon


def cheek(f, x, t):
    """Broad malar and superciliary planes, continuing into the lids."""
    u = (abs(x) - f.center) / f.half
    upper, lower = f.bounds(u, 0.0)
    below = t - lower
    arch = 0.80 * bell(t, upper - 4.8, 3.9) * bell(u, 0.04, 0.93)
    mass = (0.90 + 0.55 * f.joy) * bell(below, 7.6, 6.1) * bell(u, 0.39, 1.24)
    root = 0.70 * bell(u, -0.57, 0.78) * bell(t, upper - 0.38, 5.5)
    plane = (root - arch - mass) * ramp(abs(x), 2.4, 8.5)
    return plane * ramp(abs(x), 38, 30)


def socket(f, x, t):
    u = (abs(x) - f.center) / f.half
    upper, lower = f.bounds(u, 0.0)
    room = ramp(abs(u), 1.15, 0.82) * ramp(t - upper, -1.51, -0.12) * ramp(t - lower, 1.07, 0.12)
    # The socket closes with the lids. The convex front of the cheek
    # takes over from the curved cornea and covers the rigid white.
    cover = -0.96 * np.maximum(0, 1 - u * u) ** 0.61
    opened = 1.82 + 0.84 * bell(u, 0, 0.61)
    return room * ((1 - f.blink) * opened + f.blink * cover)


def cornea(f, x, t):
    """Compound arc swept under both canthi; independent of blink and gaze."""
    u = (x - f.center) / f.half
    top, low = f.bounds(u, 0)
    center = 118.0 + f.row - f.slant * u
    v = (t - center) / max(3.4, 0.57 * f.lidheight)
    bowl = np.clip(0.86 * u * u + 0.33 * v * v, 0, 1.25)
    z = (t - top) / np.maximum(0.70, low - top)
    bulge = np.maximum(0, 1 - u * u) * np.clip(4 * z * (1 - z), 0, 1)
    # A rolled, attached canthus covers the narrow ends. Neither the
    # external lash nor the white is allowed to float in front of it.
    base = 1.62 * bowl - 0.49 - 0.47 * bulge
    return f.face_y(x, t) + base * (1 - 0.83 * ramp(abs(u), 0.54, 0.98))


def skull_rows(f, a, n):
    """Remap the anterior grid around a moving aperture.

    The closed head is continuous down into a blind recess. Keeping the
    same columns on the lip as the mouth opens lets *both* surfaces
    interpolate on the rig; sliding a painted strip over a static muzzle
    would intersect its resting lower lip during a partial smile.
    """
    g = f.g
    step = n // 6
    u = a * (n / np.pi) / step
    au = abs(u)
    # Keep the same lateral samples at each expression; release the
    # adjacent cheek into the unmodified rings on the sides of the skull.
    inner = np.clip(u, -1, 1)
    wide = f.mouth_curve(1.0)[0]
    _, mark, height = f.mouth_curve(inner)
    lo = mark - 0.5
    hi = mark + height + 0.45
    ear = ramp(au, 1.66, 0.75)
    lo = lo * ear + (146.1 + f.lips_row - 1.9) * (1 - ear)
    hi = hi * ear + (146.1 + f.lips_row + 2.8) * (1 - ear)
    chin = f.chin - 2.1
    lo = np.clip(lo, 133.2, chin - 1.15)
    hi = np.clip(hi, lo + 0.27, chin - 0.86)
    # The first and last row of the lip roll are outside the pocket.
    span = np.array([0.0, 0.045, 0.12, 0.25, 0.45, 0.67, 0.83, 0.94, 1.0])[:, None]
    middle = lo + span * (hi - lo)
    upper = np.linspace(130.0, lo[0] - 1.06, g.q(14, 21))
    lower = np.linspace(hi[0] + 0.73, chin, g.q(9, 14))
    rows = np.vstack((upper, lo - 0.52, lo - 0.23, middle, hi + 0.14, hi + 0.41, lower))
    depth = np.interp(
        np.arange(len(rows)) - len(upper) - 2,
        [-3, -2, -1, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11],
        [0, 0.07, 0.23, 0.56, 0.83, 0.98, 1, 1, 1, 0.99, 0.88, 0.60, 0.29, 0.08, 0],
    )[:, None]
    depth = depth * ramp(au, 1.05, 0.60) * (0.77 + 4.90 * f.p["mouth"])
    active = ramp(rows, 130, lo - 1.1) * ramp(rows, chin, hi + 0.55)
    r = f.head(rows)[0]
    limit = np.minimum(wide, 0.78 * r)
    # Affine central strips and constant-angle outer strips meet exactly
    # at the corner. Monotonic x is retained at the sides of a narrow chin.
    fraction = np.clip((abs(a) - np.pi * step / n) / (np.pi / 2 - np.pi * step / n), 0, 1)
    corner = np.arcsin(limit / r)
    xx = np.where(au <= 1, limit * u, np.sign(a) * r * np.sin(corner + (np.pi / 2 - corner) * fraction))
    xx = np.where(np.cos(a) > 0, xx, r * np.sin(a))
    xx = r * np.sin(a) * (1 - active) + xx * active
    start = np.r_[f.profile[:3, 0], np.linspace(53, 107, 20), np.linspace(109, 129, g.q(21, 31))]
    end = f.chin - np.array([1.45, 0.9, 0.54, 0.25, 0.08, 0])
    v = np.vstack(
        (
            np.broadcast_to(start[:, None], (len(start), a.size)),
            rows,
            np.broadcast_to(end[:, None], (len(end), a.size)),
        )
    )
    r, front, back, _ = f.head(v)
    x = r * np.sin(a)
    mouth = slice(len(start), len(start) + len(rows))
    x[mouth] = xx
    c = np.cos(a) + np.zeros_like(v)
    c[mouth] = np.sign(c[mouth]) * np.sqrt(np.maximum(0, 1 - (xx / r[mouth]) ** 2))
    y = np.where(
        c > 0,
        f.face_y(x, v) + socket(f, x, v),
        (back + front) * 0.5 + (back - front) * 0.5 * np.maximum(-c, 0.0),
    )
    y[mouth] += depth
    return x, y, v, c


def oral(f, g, x, xx, t, v, color):
    """Separate arch, tongue and vault using the original row pigments."""
    opened = f.p["mouth"]
    fall = ramp(abs(x), 0.98, 0.54)
    rise = ramp(v, 0, 0.16) * ramp(v, 1.0, 0.76)
    front = f.face_y(xx, t)
    y = front - 0.44 + rise * fall * (0.31 + opened * 3.44)
    y += 0.04 * fall
    # Put the rear-wall paint behind the two projected volumes. Teeth
    # and tongue keep the same colour samples as the original mouth.
    rear = np.broadcast_to(color[:, 4:5], color.shape).copy()
    rear[:, 0] = color[:, 0]
    rear[:, -1] = color[:, -1]
    p = stack(xx, y, t)
    ribbon(g, "Smile", "mouth", p, p + [0, 0.88, 0], rear)
    for key, start, stop in (("Enamel", 1, 5), ("Tongue", 5, 12)):
        q = v[:, start:stop]
        # Re-evaluate the aperture at each part's own lateral station.
        # Every column has a strictly increasing vertical parameter even
        # at a nearly closed corner or in a partial smile.
        u = x * (0.934 if key == "Enamel" else 0.925)
        lateral, edge, gap = f.mouth_curve(u)
        if key == "Enamel":
            level = q * (1 + u * u * (1 - q) * 0.89)
            dome = 0.47 + 1.02 * x * x + 0.18 * ((q - 0.125) / 0.073) ** 2
        else:
            base = 0.325 + 0.306 * x * x
            level = base + (0.996 - base) * (q - 0.29) / 0.71
            dome = 0.38 + 1.19 * x * x + 1.67 * ((q - 0.73) / 0.45) ** 2
        z = edge + gap * level
        front = f.face_y(lateral, z)
        arc = ramp(abs(u), 0.98, 0.54)
        recess = ramp(level, 0, 0.16) * ramp(level, 1, 0.76) * arc * (0.31 + opened * 3.44)
        clearance = np.minimum((0.14 + opened * dome) * arc, recess - 0.047)
        p = stack(lateral, front - 0.44 + clearance, z)
        ribbon(g, key, "mouth", p, p + [0, 0.51, 0], color[:, start:stop])
    return y


def lip_roll(u, q, label):
    middle = ramp(abs(u), 0.99, 0.6)
    thick = 0.55 if label == "Cupid" else 0.69
    bulge = 0.33 + middle * (0.22 + thick * np.sin(q * np.pi) ** 0.86)
    return bulge * (1 - ramp(q, 0.38, 1)) - 0.31 * q**3


def shell_clearance(head, figure):
    """Keep the inverted contour shell outside the two concave features.

    Taper the geometric offset in the new pockets instead of allowing an
    outward extrusion to fold back through itself. Leave the silhouette at
    full thickness; this is separate from the weights of deforming bones.
    """
    shell = head.modifiers.get("Atelier • Line")
    if shell is None:
        return
    from .face import Face

    # A wide rectangular mask erases the far cheek and even the nose
    # in profile. Limit the reduction to actual inward folds, dilated
    # by one edge so the solidify rim does not fold at their boundary.
    x, y, t = figure.local["Face.Head"].T
    f = Face(figure.frame, figure.cfg["face"], style=figure.cfg["style"])
    _, front, back, _ = f.head(t)
    anterior = ramp(y, (front + back) * 0.5 - 1, front + 0.12 * (back - front))
    relief = np.maximum(0.0, y - f.face_y(x, t)) * anterior
    relief *= ramp(t, f.chin - 4, f.chin - 6)
    inside = ramp(relief, 0.012, 0.13)
    edges = np.empty(2 * len(head.data.edges), dtype=np.int32)
    head.data.edges.foreach_get("vertices", edges)
    i, j = edges.reshape(-1, 2).T
    guard = inside.copy()
    np.maximum.at(guard, i, inside[j])
    np.maximum.at(guard, j, inside[i])
    # Densely sampled lip rolls need clearance on both flanks.
    band = guard * ramp(t, 137, 141)
    np.maximum.at(guard, i, band[j])
    np.maximum.at(guard, j, band[i])
    # The two mouth corners shorten and spread laterally in Joy.
    # Keep the shell off those creases through the entire interpolation.
    distance = t - 146.1 - f.lips_row
    flank = ramp(abs(x), 5, 8) * ramp(abs(x), 17.5, 13.8)
    crease = ramp(distance, -7.1, -4.2) * ramp(distance, 7.4, 4.7)
    guard = np.maximum(guard, flank * crease * ramp(y, -23, -35))
    weight = np.rint((1 - guard) * 32).astype(int)
    group = head.vertex_groups.new(name="Atelier • Socket clearance")
    for i in np.unique(weight):
        group.add(np.flatnonzero(weight == i).tolist(), float(i) / 32, "REPLACE")
    shell.vertex_group = group.name
    shell.thickness_vertex_group = 0.015


def smile(f):
    """Roll the lower orbit upward with the cheek; leave eyes free to blink."""
    for key, part in f.g.pieces.items():
        if not key.startswith(f.g.prefix) or ".Eye." not in key:
            continue
        if key.endswith(".Light3"):
            # The low reflection slides over the cornea ahead of the
            # rising waterline, as one rigid patch, even at full gaze.
            part.points[:, 2] -= min(1.05, 0.18 + 0.087 * f.lidheight)
            part.points[:, 1] -= 0.22
        if key.endswith(("Brow", "Iris", "Sclera")) or ".Eye.Light" in key:
            continue
        x, _, t = part.points.T
        u = (abs(x) - f.center) / f.half
        upper, lower = f.bounds(u, 0)
        margin = ramp(t, upper + 0.1, lower + 0.36)
        lift = min(1.12, 0.108 * f.lidheight) * ramp(abs(u), 1.02, 0.56)
        # Only the flexible lid and lash line follow the smiling cheek.
        # Applying a second vertical shear to a sideways gaze folds the
        # last clipped columns of an iris. Its grid stays in eye space.
        delta = lift * margin * ramp(t, lower + 5.6, lower + 1.09)
        if key.endswith("LidBottom"):
            # Keep the attachment embedded below the rising waterline.
            # The two halves of the closed panel use the same column order.
            n = f.g.q(8, 12)
            edge = np.tile(np.linspace(0.0, 1.0, n), len(x) // n)
            delta *= ramp(edge, 0.0, 0.84)
        part.points[:, 1] -= 0.42 * delta
        t -= delta
