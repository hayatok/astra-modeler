# SPDX-License-Identifier: GPL-3.0-or-later
"""Read a sparse hair envelope in head space. Keep the original pixels out of the model."""

import numpy as np

from .settings import resolve


def profile(rgb, cell, fringe):
    """Measure outer radii and a skin-coloured window above the brows.

    The frontal camera is the one used by the face fit. Sample broad bands
    instead of individual hairs, and leave cropped edges unconstrained.
    """
    camera = cell.get("camera")
    if not camera or max(abs(camera[k]) for k in ("yaw", "pitch", "roll")) > 3:
        raise ValueError("Measure hair on a registered front portrait within three degrees of straight on")
    scale = camera["scale"]
    x0, y0 = camera["offset"]
    h, w = rgb.shape[:2]
    if min(h, w) < 96 or scale < 1 or not 0 < x0 < w or not 0 < y0 < h:
        raise ValueError("The front portrait is too small or off-centre to measure hair")
    # Scale-independent sampling grid (two samples per head-space unit).
    rows = np.arange(48, 164, 0.5)
    cols = np.arange(-120, 120.5, 0.5)
    x = np.rint(x0 + cols * scale).astype(int)
    y = np.rint(y0 + (rows - 118) * scale).astype(int)
    within = (x >= 0) & (x < w)
    valid = (y >= 0) & (y < h)
    image = rgb[np.clip(y[:, None], 0, h - 1), np.clip(x, 0, w - 1), :3].astype(float)
    # Top corners avoid the jacket and, for a ponytail, the lower lengths.
    patch = max(2, min(w, h) // 20)
    corners = np.concatenate([rgb[:patch, :patch, :3], rgb[:patch, -patch:, :3]], axis=1)
    paper = np.median(corners, axis=(0, 1))
    noise = np.percentile(abs(corners - paper), 75)
    if noise > 21:
        raise ValueError("Hair needs a quiet background. Mark hair_outline by hand for this drawing")
    contrast = np.max(abs(image - paper), axis=-1)
    inside = (contrast > max(22, 3 * noise)) & within
    # Require neighbours to discount isolated ink flecks or isolated strands.
    support = np.zeros_like(inside, dtype=int)
    for dx in range(-2, 3):
        support[:, 2:-2] += inside[:, 2 + dx : len(cols) - 2 + dx]
    solid = inside & (support >= 3)
    idx = np.stack((np.argmax(solid, axis=1), len(cols) - 1 - np.argmax(solid[:, ::-1], axis=1)), axis=1)
    radii = cols[idx] * [-1, 1]
    good = valid[:, None] & (radii >= 17) & (radii < 115) & (x[idx] >= 2) & (x[idx] < w - 2)
    stations = []
    for t in range(55, 156, 5):
        m = abs(rows - t) < 2.5
        pair = []
        for k in (0, 1):
            values = radii[m & good[:, k], k]
            pair.append(float(np.median(values)) if len(values) >= 4 else None)
        if None not in pair:
            stations.append([t, *pair])
    if sum(1 for t, *_ in stations if t <= 118) < 4:
        raise ValueError("Not enough visible crown. Use a wider portrait with background on both sides")
    # A low-pass three-station filter preserves handedness. Spikes from
    # jewellery do not become sharp corners on the next generation.
    a = np.array(stations, float)
    a[1:-1, 1:] = 0.5 * a[1:-1, 1:] + 0.25 * (a[2:, 1:] + a[:-2, 1:])
    result = dict(
        hair_outline=a.round(3).tolist(),
        suggested={"construction": "contour"},
        background=paper.round(1).tolist(),
        unmeasured_rows=21 - len(stations),
    )
    if fringe == "split":
        # Sample just below the eyes, away from the nose bridge. When
        # colour separation fails we keep the artist's original opening.
        chin = valid & (rows >= 126) & (rows <= 133)
        if not chin.any():
            return result
        skin = np.median(image[chin][:, (abs(cols) >= 6) & (abs(cols) <= 12)], axis=(0, 1))
        tint = np.linalg.norm(image - skin, axis=-1)
        plain = (tint < 56) & within
        middle = plain[:, abs(cols) <= 3].mean(axis=1) >= 0.70
        hits = rows[middle & valid & (rows >= 72) & (rows < 100)]
        width = []
        for row in plain[valid & (rows >= 91) & (rows <= 97)]:
            # Start at centre. Ignore narrow lines over the skin.
            span = []
            for side in (row[len(cols) // 2 :: -1], row[len(cols) // 2 :]):
                first = np.flatnonzero(np.convolve(~side, [1, 1, 1], mode="valid") >= 3)
                if len(first):
                    span.append(first[0] * 0.5)
            if len(span) == 2 and min(span) >= 5 and max(span) <= 28:
                width.append(np.mean(span))
        if len(width) >= 4:
            result["suggested"]["opening"] = float(np.clip(np.median(width), 6, 25))
            if len(hits) >= 6 and 75 <= hits[0] <= 94:
                result["suggested"]["hairline"] = float(hits[0])
    return result


def fit(settings, layout, path):
    from ..registration import crop_slice, image_data
    from ..spec import digest

    if not layout or "portrait" not in layout:
        raise ValueError("Use a front portrait with the drawing and measurements")
    if settings["hair"]["style"] in ("free", "braids"):
        raise ValueError("Contour supports bob, crop, tail and flow. Choose a base cut first")
    if settings["hair"]["construction"] == "pattern" and settings["locks"]:
        raise ValueError(
            "Start from a copy without pattern locks and lock_style. Existing edits were not changed"
        )
    cell = layout["portrait"]
    rgb, _ = image_data(path)
    y, x = crop_slice(cell, rgb.shape[1::-1])
    result = profile(rgb[y, x], cell, settings["hair"]["fringe"])
    result.update(source_sha256=digest(path), camera=cell["camera"], crop=cell["crop"])
    draft = {
        **settings,
        "hair": {**settings["hair"], **result["suggested"]},
        "hair_outline": result["hair_outline"],
    }
    return resolve(draft), result


def residuals(layout):
    """Report which real lock controls each outer boundary before meshing.

    Intersect the sweep grid's edges with each horizontal station. This is
    the rest-pose envelope. It excludes skin, clips, ribbons, line modifiers,
    the scalp lining and the body, any of which may change a rendered edge.
    """
    from .sight import rings

    if not layout.cut or not len(layout.outline):
        return None
    outline = np.asarray(layout.outline)
    heights = outline[:, 0]
    sides = [{}, {}]
    for key, rec in layout.records.items():
        for grid in rings(layout, key, rec):
            # Longitudinal edges, section edges, and both boundary poles.
            start = np.concatenate((grid[:-1], grid), axis=0).reshape(-1, 3)
            end = np.concatenate((grid[1:], np.roll(grid, 1, axis=1)), axis=0).reshape(-1, 3)
            x, _, t = start.T
            dx, _, dt = (end - start).T
            lo = np.minimum(t, t + dt)
            hi = np.maximum(t, t + dt)
            for h in heights[(heights >= lo.min()) & (heights <= hi.max())]:
                hit = (lo <= h) & (h <= hi) & (abs(dt) > 1e-8)
                if not np.any(hit):
                    continue
                at = x[hit] + dx[hit] * (h - t[hit]) / dt[hit]
                for bounds, radius in zip(sides, (-at.min(), at.max())):
                    if radius > bounds.get(h, (0, None))[0]:
                        bounds[h] = (float(radius), key)
    measurements = []
    for h, left, right in outline:
        for side, target, hits in zip(("image_left", "image_right"), (left, right), sides):
            radius, key = hits.get(h, (0, None))
            measurements.append(
                dict(
                    row=float(h),
                    side=side,
                    lock=key,
                    target=float(target),
                    radius=round(radius, 3) if key else None,
                    delta=round(radius - float(target), 3) if key else None,
                )
            )
    worst = sorted([m for m in measurements if m["lock"]], key=lambda m: -abs(m["delta"]))
    return dict(
        samples=measurements,
        largest=worst[:4],
        unmeasured=len(measurements) - len(worst),
        units="Head space. Viewer's left and right. Positive delta extends beyond the drawing.",
        scope="Swept guides only. Excludes scalp, ears, line art and accessories. Check the render before editing individual locks.",
    )


def taper(grid):
    """Largest local diameter drop on the falling section above the brow.

    A maximum chord is invariant under rigid roll of the cross-section.
    Sample a fixed descent in head space. Exclude the intended pointed tip,
    the crown, folds and paths too short for the comparison.
    """
    h = grid[:, :, 2].mean(axis=1)
    if np.any(np.diff(h) <= 0):
        return None
    start = np.arange(71, 95.01, 0.25)
    start = start[(start >= h[0]) & (start + 8 <= h[-1] - 10)]
    if not len(start):
        return None
    delta = grid[:, :, None, :] - grid[:, None, :, :]
    diameter = np.linalg.norm(delta, axis=-1).max(axis=(1, 2))
    a = np.interp(start, h, diameter)
    b = np.interp(start + 8, h, diameter)
    loss = 1 - b / np.maximum(a, 1e-8)
    i = np.argmax(loss)
    return dict(
        row=float(start[i]),
        before=round(float(a[i]), 5),
        after=round(float(b[i]), 5),
        drop=round(max(0.0, float(loss[i])), 5),
    )


def fringe_taper(layout):
    """A review aid only. Never smooth away an artist's deliberate edit."""
    from .sight import rings

    if not layout.cut:
        return None
    rows = []
    for key, rec in layout.records.items():
        if rec["zone"] != "fringe" or rec["rank"] == "accent" or rec["weave"]:
            continue
        row = taper(next(rings(layout, key, rec)))
        if row:
            rows.append(dict(lock=key, **row))
    if not rows:
        return None
    rows.sort(key=lambda row: -row["drop"])
    return dict(
        locks=rows,
        review=[row["lock"] for row in rows if row["drop"] >= 0.65],
        scope="Downward fringe locks only. Maximum 3D ring diameter loss over 8 head units, starting at rows 71–95 in 0.25 steps, excluding the last 10 units. Review drops of 65% or more by eye.",
    )
