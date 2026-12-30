# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional local ink measurements. Never resample the art onto a mesh.

A canthus pair and two lid stations bound each search. Ambiguous edges are
omitted. All additions become ordinary editable, crop-local guide marks.
"""

import numpy as np


def runs(mask):
    boundaries = np.flatnonzero(np.diff(np.r_[False, mask, False].astype(np.int8)))
    return boundaries.reshape(-1, 2)


def ink_start(column, centre, radius, contrast, target, limit):
    """Top edge of a sufficiently thick stroke near the expected line."""
    candidates = []
    for start, stop in runs(column < contrast):
        if start < 1 or abs(start - target) > radius:
            continue
        if stop - start < limit or stop < centre - 0.47 * radius:
            continue
        if np.max(column[max(0, start - int(radius)) : start]) - np.min(column[start:stop]) < 49:
            continue
        candidates.append((abs(start - target), start))
    return min(candidates)[1] if candidates else None


def lower_edge(column, centre, radius):
    best = None
    for y in range(max(2, round(centre - radius)), min(len(column) - 2, round(centre + radius) + 1)):
        depth = max(3, int(radius * 0.84))
        contrast = min(column[max(0, y - depth) : y].max(), column[y + 1 : y + depth + 1].max()) - column[y]
        score = contrast - 26 * abs(y - centre) / radius
        if score > 32 and (not best or score > best[0]):
            best = score, y
    return best[1] + 0.5 if best else None


def reflection(patch, x0, y0, cx, cy, radius):
    """Measure one compact catchlight surrounded by darker iris pigment."""
    h, w = patch.shape
    if min(w, h) < 5:
        return None
    ys, xs = np.mgrid[:h, :w]
    vertical = np.clip(h * 0.59, radius * 1.02, radius * 1.38)
    field = ((xs + x0 - cx) / radius) ** 2 + ((ys + y0 - cy) / vertical) ** 2 < 0.90**2
    bright = (patch >= 221) & field
    if not bright.any() or bright.sum() > 0.24 * field.sum():
        return None
    candidates = []
    for y, x in zip(*np.nonzero(bright)):
        if not bright[y, x]:
            continue
        stack = [(y, x)]
        bright[y, x] = False
        group = []
        while stack:
            i, j = stack.pop()
            group.append((i, j))
            for a, b in ((i - 1, j), (i, j - 1), (i + 1, j), (i, j + 1)):
                if 0 <= a < h and 0 <= b < w and bright[a, b]:
                    bright[a, b] = False
                    stack.append((a, b))
        if len(group) < max(3, 0.003 * radius**2):
            continue
        yy, xx = np.asarray(group).T
        ry, rx = np.ptp(yy) + 1, np.ptp(xx) + 1
        if not 0.46 <= rx / ry <= 2.0 or len(group) / (rx * ry) < 0.47 or max(rx, ry) > 0.72 * radius:
            continue
        x1, y1 = xx.mean(), yy.mean()
        extent = np.sqrt(len(group) / np.pi)
        if np.hypot((x0 + x1 - cx) / radius, (y0 + y1 - cy) / vertical) + extent / vertical > 0.95:
            continue
        angle = np.arange(16) * np.pi / 8
        band = max(2.0, extent * 1.45)
        row = np.rint(y1 + np.sin(angle) * band).astype(int).clip(0, h - 1)
        col = np.rint(x1 + np.cos(angle) * band).astype(int).clip(0, w - 1)
        if np.median(patch[row, col]) < 146:
            candidates.append((len(group), x0 + x1 + 0.5, y0 + y1 + 0.5, extent))
    return max(candidates)[1:] if candidates else None


def iris_boundary(light, outer):
    """Find the pupil-side edge of the inner white in canthus-to-ear rows."""
    n, w = light.shape
    if n < 3:
        return None
    step = max(2, round(w * 0.032))
    # A full-height stripe of ink from hair or the lash must not replace
    # the iris. Do not accept pigment that immediately returns to white.
    start = max(step, round(w * 0.058))
    stop = round(w * 0.41)
    candidates = []
    for k in range(start, stop):
        if not w * 0.35 < outer - k < w * 0.79:
            continue
        bright = np.median(light[:, k - step : k], axis=1)
        dark = np.median(light[:, k : k + step], axis=1)
        continuation = np.median(light[:, k + step : k + step * 3], axis=1)
        gain = bright - dark
        support = (bright > 128) & (dark < 164) & (gain > 34) & (continuation < bright - 15)
        if support.sum() < max(3, 0.41 * n):
            continue
        score = np.median(gain) + 31 * support.mean() - 0.32 * k
        candidates.append((score, k))
    return max(candidates)[1] if candidates else None


def detect(rgb, cell, *, brows=False):
    """Return suggestions only. Neither existing annotations nor check points can be replaced."""
    w, h = cell["crop"][2:]
    if rgb.shape != (h, w, 3):
        raise ValueError("Pass the original, unscaled portrait crop")
    existing = cell["marks"]
    marks = {k: v for k, v in existing.items() if k not in cell["check"]}
    found = {}
    skipped = {}
    camera = cell.get("camera", cell)
    if abs(camera["yaw"]) > 18 or abs(camera["pitch"]) > 15 or abs(camera.get("roll", 0)) > 12:
        return {}, {"portrait": "Use a near-frontal drawing for line sampling"}

    def add(k, x, y):
        if k not in existing and 0 <= x < w and 0 <= y < h:
            found[k] = [round(float(x), 2), round(float(y), 2)]

    # Keep arithmetic local. At most two small strips are ever converted
    # to floating point, even for a large input sheet.
    for side, sign in ((".R", -1), (".L", 1)):
        if not all(k + side in marks for k in ("inner", "outer", "upper", "lower")):
            skipped[side[1]] = "Mark both corners and the central upper and lower lid"
            continue
        a, b = marks["inner" + side], marks["outer" + side]
        top, bottom = marks["upper" + side][1], marks["lower" + side][1]
        width = sign * (b[0] - a[0])
        height = bottom - top
        if not (
            32 <= width <= 768 and 0.14 * width < height < 1.1 * width and abs(a[1] - b[1]) < width * 0.44
        ):
            skipped[side[1]] = "Need a clear eye, 32 to 768 px between corners, with the lids in order"
            continue

        def column(x):
            r = max(1, round(width * 0.013))
            i = int(x)
            y0, y1 = max(0, int(top - width * 0.6)), min(h, int(bottom + width * 0.4) + 1)
            colour = rgb[y0:y1, max(i - r, 0) : i + r + 1]
            return np.median(colour @ np.array([0.30, 0.55, 0.15]), axis=1), y0

        mid = (a[0] + b[0]) / 2
        raw, row = column(mid)
        floor, paper = np.percentile(raw, [7, 88])
        if paper - floor < 70:
            skipped[side[1]] = "Low ink contrast"
            continue
        cut = floor + 0.48 * (paper - floor)
        start = ink_start(
            raw, top - row, width * 0.106, cut, top - row - width * 0.10, max(2, width * 0.042)
        )
        if start is not None and 0.036 * width < top - row - start < 0.19 * width:
            add("lashTop" + side, mid, start + row)
        stroke = marks.get("lashTop" + side, found.get("lashTop" + side))
        for fraction, label in ((0.25, "In"), (0.75, "Out")):
            x = a[0] + sign * width * fraction
            col, offset = column(x)
            chord = a[1] + (b[1] - a[1]) * fraction
            apex = (a[1] + b[1]) / 2
            low = chord + (bottom - apex) * 0.86
            high = chord + (top - apex) * 0.82
            band = max(3.0, min(width * 0.069, height * 0.20))
            edge = lower_edge(col, low - offset, band)
            if edge is not None and edge + offset > high + height * 0.42:
                add("lower" + label + side, x, edge + offset)
            if stroke:
                thick = (top - stroke[1]) * (0.72 if label == "In" else 1.06)
                first = ink_start(
                    col, high - offset, band + 1, cut, high - offset - thick, max(2, thick * 0.52)
                )
                if first is not None:
                    search = first + thick
                    i = max(1, int(search - 0.31 * thick))
                    j = min(len(col) - 1, round(search + 0.34 * thick) + 1)
                    if j > i:
                        result = i + np.argmax(col[i + 1 : j + 1] - col[i - 1 : j - 1])
                        if col[result + 1] - col[result - 1] > 47:
                            search = result + 0.5
                    if abs(search + offset - high) <= band and low - (search + offset) > height * 0.40:
                        add("upper" + label + side, x, search + offset)
        if brows and "brow" + side in marks:
            x, y = marks["brow" + side]
            col, offset = column(x)
            c = y - offset
            if 0 < c < len(col) - 1:
                ink = col[int(c)]
                if ink < paper - 40:
                    start = ink_start(col, c, 0.055 * width, (ink + paper) / 2, c - 0.04 * width, 2)
                    if start is not None and 0.016 * width < c - start < 0.094 * width:
                        add("browTop" + side, x, start + offset)
        # Start at a marked ear-side edge and find the opposite
        # sclera-to-iris boundary. Require a run of light sclera and
        # several darker samples on the iris side to reject glints.
        if "rim" + side not in marks:
            continue
        rim, y = marks["rim" + side]
        if not top < y < bottom or not 0.50 < sign * (rim - a[0]) / width < 1.01:
            continue
        across = np.arange(round(width))
        ix = np.floor(a[0] + sign * across).astype(int).clip(0, w - 1)
        if height > width * 0.32 and "irisIn" + side not in existing:
            # A single horizontal scan can stop on the tapered lash where
            # it crosses the inner white. Require a sustained white-to-dark
            # transition in several rows. Let the edge curve near the lid.
            iy = np.rint(y + height * np.array([-0.088, -0.041, 0, 0.044, 0.089, 0.138, 0.19]))
            iy = np.unique(iy[(iy >= top) & (iy < bottom) & (iy >= 0) & (iy < h)]).astype(int)
            light = rgb[iy[:, None], ix[None, :]].min(axis=2).astype(float)
            edge = iris_boundary(light, sign * (rim - a[0]))
            if edge is not None:
                add("irisIn" + side, a[0] + sign * edge, y)
        inside = marks.get("irisIn" + side, found.get("irisIn" + side))
        if not inside:
            continue
        centre = (rim + inside[0]) * 0.5
        radius = abs(rim - centre)
        if not 0.15 * width < radius < 0.42 * width:
            continue
        i, j = max(0, int(centre - radius)), max(0, int(top))
        patch = rgb[j : int(bottom) + 1, i : int(centre + radius) + 1].min(axis=2)
        glint = reflection(patch, i, j, centre, y, radius)
        if glint:
            gx, gy, size = glint
            add("glint" + side, gx, gy)
            if "glint" + side not in existing:
                add("glintEdge" + side, gx + size, gy)
    return found, skipped


def augment(layout, path, *, brows=False):
    from ..registration import crop_slice, image_data
    from ..spec import digest
    from . import measure

    if "portrait" not in layout:
        raise ValueError("To read face lines, mark a portrait crop first")
    cell = layout["portrait"]
    full, _ = image_data(path)
    y, x = crop_slice(cell, full.shape[1::-1])
    points, skipped = detect(full[y, x], cell, brows=brows)
    augmented = {
        **cell,
        "marks": {**cell["marks"], **points},
        "sampled": [*cell.get("sampled", []), *points],
    }
    result = measure.guide({**layout, "portrait": augmented})
    evidence = dict(
        source_sha256=digest(path),
        added=points,
        skipped=skipped,
        brows=brows,
        note="Estimates from local pigment edges. Inspect the added marks on the original crop. Hidden lines, hair and heavy shadow may need correction. No reserved mark was read.",
    )
    return result, evidence
