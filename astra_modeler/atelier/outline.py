# SPDX-License-Identifier: GPL-3.0-or-later
"""A bounded second pass on the body in front/side drawing coordinates.

Keep guide curves intact. Ignore hair and ornaments when forming constraints.
Use visible triangle edges, never axes aligned to the current bounding box.
Reserve the rear view and the independent final renders for verification.
"""

import numpy as np

from ..registration import crop_slice, image_data
from ..spec import digest
from . import measure
from .assembly import Character
from .geometry import Proportions
from .settings import LIMITS, resolve
from .sheets import expanded, margin, mask


class Cloud:
    """The same rest points as the assembly. Subset them for fast derivatives."""

    def __init__(self, cfg, registry=None):
        figure = Character(cfg, registry=registry)
        points, faces, parts, weights, allowed = [], [], [], [], []
        base = 0
        for k, piece in figure.frame.pieces.items():
            if k.startswith(("Hair.", "Face.")):
                continue
            p = figure.local[k]
            is_body = k in figure.cage.transfer
            region = figure.extensions["garments"].get(k, {}).get("space", figure.space.location(k))
            parts.extend(["skin" if is_body else region] * len(p))
            weights.append(figure.cage.transfer[k][1][:, :2].sum(axis=1) if is_body else np.zeros(len(p)))
            points.append(p)
            faces.extend(
                (base + f[0], base + f[i], base + f[i + 1])
                for f in piece.faces
                for i in range(1, len(f) - 1)
            )
            allowed.extend([not k.startswith(("Sash.", "Uniform.Pin", "Uniform.Tie"))] * len(p))
            base += len(p)
        self.triangles = np.array(faces, dtype=np.int32)
        self.moving = np.asarray(allowed)
        self.parts = np.asarray(parts)
        self.local = np.concatenate(points)
        self.weights = np.concatenate(weights)
        self.sculpt = cfg["sculpt"]
        self.sleeve = cfg["outfit"]["sleeve"]

    def sample(self, indices=None):
        p = self.local if indices is None else self.local[indices]
        parts = self.parts if indices is None else self.parts[indices]
        weights = self.weights if indices is None else self.weights[indices]
        batches = []
        for k in np.unique(parts):
            ids = np.flatnonzero(parts == k)
            batches.append((ids, p[ids], str(k), weights[ids] if k == "skin" else None))

        def evaluate(body):
            q = np.empty_like(p)
            warp = Proportions(body, self.sculpt, self.sleeve)
            for subset, pts, group, arm in batches:
                q[subset] = warp.world(pts, group, arm)
            return q

        return evaluate


def scan(xy, faces, shape, stride):
    """Intersect projected triangles with horizontal pixel-centre scanlines.

    Accumulate interval endpoints in integer pixels, but preserve the exact
    geometry, edge normals and barycentric weights of each boundary sample.
    A closed mesh has a single winding on the visible side, with the changes
    on neighbouring interior edges cancelling. No depth sorting is needed.
    """
    h, w = shape
    # Projected winding filters triangles facing away. Flipping the screen axes
    # in the vertical pass still gives the same silhouette for closed volumes.
    a, b, c = xy[faces].transpose(1, 0, 2)
    ab, ac = b - a, c - a
    side = faces[ab[:, 0] * ac[:, 1] > ab[:, 1] * ac[:, 0]]
    ends = np.stack([side.ravel(), side[:, [1, 2, 0]].ravel()], axis=1)
    # Cancel the two opposite uses of every interior edge *before*
    # choosing a subpixel hit. Otherwise a diagonal next to a silhouette
    # can win the same pixel and supply the fit with a spurious normal.
    lo = ends.min(axis=1).astype(np.int64)
    hi = ends.max(axis=1)
    eid = lo * len(xy) + hi
    order = np.argsort(eid)
    adjacent = np.diff(eid[order]) == 0
    run = np.pad(adjacent, (1, 1))
    match = np.flatnonzero(adjacent & ~run[:-2] & ~run[2:])
    pair = match[ends[order[match], 0] == ends[order[match + 1], 1]]
    clean = np.ones(len(ends), bool)
    clean[order[pair]] = clean[order[pair + 1]] = False
    ends = ends[clean]
    y0, y1 = xy[ends, 1].T
    rows = (h + stride - 1) // stride
    start = np.clip(np.ceil((np.minimum(y0, y1) - 0.5) / stride).astype(int), 0, rows)
    stop = np.clip(np.ceil((np.maximum(y0, y1) - 0.5) / stride).astype(int), 0, rows)
    n = stop - start
    if n.sum() > 4_000_000:
        raise ValueError("Excessive outline projection. Check the design scale.")
    idx = np.repeat(np.arange(len(n)), n)
    y = start[idx] + np.arange(len(idx)) - (np.cumsum(n) - n)[idx]
    e = ends[idx]
    a, b = xy[e].transpose(1, 0, 2)
    dx, dy = (b - a).T
    t = (stride * y + 0.5 - a[:, 1]) / dy
    hit = a[:, 0] + dx * t
    x = np.clip(np.ceil(hit - 0.5).astype(int), 0, w)
    sign = -np.sign(dy)
    offset = y * (w + 1) + x
    change = np.bincount(offset, weights=sign, minlength=rows * (w + 1)).reshape(rows, w + 1)
    bitmap = np.cumsum(change[:, :w], axis=1) > 0
    boundary = np.diff(np.pad(bitmap.astype(np.int8), ((0, 0), (1, 1))), axis=1)
    normal = np.column_stack([dy, -dx]) / np.hypot(dx, dy)[:, None]
    valid = (boundary[y, x] == sign) & (x > 0) & (x < w) & (np.abs(normal[:, 0]) > 0.4)
    indices = np.flatnonzero(valid)
    order = np.lexsort(((hit * sign)[indices], offset[indices]))
    indices = indices[order]
    i = indices[np.flatnonzero(np.diff(offset[indices], prepend=-1))]
    return bitmap, e[i], t[i], np.column_stack([hit[i], stride * y[i] + 0.5]), normal[i], sign[i]


class Plate:
    def __init__(self, view, cell, pixels, height):
        center, top, ground = cell["origin"]
        self.view = view
        self.scale = (ground - top) / height
        self.weight = 1000 / (ground - top)
        self.shift = np.array([center, ground])
        self.index = [int(view == "side"), 2]
        self.stride = max(1, round((ground - top) / 237))
        self.pixels = pixels
        self.start = int(round(top + (ground - top) * 0.166))
        self.end = int(round(ground))
        self.ref = self.pixels[:: self.stride]
        self.rows = slice((self.start + self.stride - 1) // self.stride, self.end // self.stride)

    def project(self, pts):
        return self.shift + pts[:, self.index] * [self.scale, -self.scale]

    def match(self, pts, cloud):
        flat = self.project(pts)
        matched = []
        # Combining the two scan directions keeps near-horizontal cuffs,
        # shoulder lines and shoe tops in the solve.
        for flip in (False, True):
            use = self.pixels.T if flip else self.pixels
            xy = flat[:, ::-1] if flip else flat
            bitmap, edges, t, hit, normal, direction = scan(xy, cloud.triangles, use.shape, self.stride)
            if not flip:
                a, b = bitmap[self.rows], self.ref[self.rows]
                score = float((a & b).sum() / max(1, (a | b).sum()))
            if not len(edges):
                continue
            target = np.diff(np.pad(use[:: self.stride].astype(np.int8), ((0, 0), (1, 1))), axis=1)
            on_row = (hit[:, 1] - 0.5) / self.stride
            # Search along the same row and retain only entries or only
            # exits. Unmatched limbs and flared garments are left alone.
            distance = np.full(len(edges), np.inf)
            span = 2.0 * target.shape[1]
            for side in (-1, 1):
                ids = direction == side
                rows, cols = np.where(target == side)
                if not len(rows):
                    continue
                order = span * rows + cols
                values = span * on_row[ids] + hit[ids, 0]
                j = order.searchsorted(values)
                near = order[np.maximum(0, j - 1)] - values
                far = order[np.minimum(len(order) - 1, j)] - values
                distance[ids] = np.where(np.abs(near) < np.abs(far), near, far)
            height = hit[:, 0 if flip else 1]
            keep = (
                cloud.moving[edges[:, 0]]
                & (height > self.start)
                & (height < self.end - 2)
                & (np.abs(distance) * self.weight < 23.0)
            )
            displacement = normal[:, 0] * distance * self.weight
            if flip:
                normal = normal[:, ::-1]
            matched.append((edges[keep], t[keep], normal[keep], displacement[keep]))
        if not matched or sum(len(m[0]) for m in matched) < 24:
            raise ValueError(
                "Too few visible body edges near " + self.view + ". Verify guide crop and scale."
            )
        edge, t, n, d = (np.concatenate(group) for group in zip(*matched))
        return score, edge, t, n, d


def plates(layout, drawing, height):
    color, alpha = image_data(drawing)
    h, w = alpha.shape
    out = []
    for view, cell in layout["views"].items():
        if view == "back":
            continue
        r, c = crop_slice(cell, (w, h))
        source = mask(color[r, c], alpha[r, c], layout["threshold"])
        out.append(Plate(view, expanded(cell), np.pad(source, margin(cell)), height))
    return out


def refine(cfg, layout, drawing, *, rounds=5, registry=None):
    """Fit only body controls and require progress in the front/side projection."""
    if "front" not in layout["views"]:
        raise ValueError("An outline fit requires a front full-body crop")
    body = cfg["body"]
    dims = [k for k in layout["adjust"] if k not in ("head", "bust")]
    if "side" not in layout["views"]:
        dims = [k for k in dims if k not in ("depth", "upper_offset", "hip_offset", "knee_offset")]
    if not dims:
        raise ValueError("Choose at least one adjustable body dimension for the outline")
    images = plates(layout, drawing, body["height"])
    cloud = Cloud(cfg, registry)
    evaluate = cloud.sample()
    start = np.array([body[k] for k in dims])
    _, lo, hi = np.array([LIMITS["body"][k] for k in dims], float).T
    span = (hi - lo) * 0.5
    low, high = np.maximum(-0.64, (lo - start) / span), np.minimum(0.64, (hi - start) / span)
    zero = np.zeros_like(start)
    observations = [
        (v, k, cell, np.asarray(p)) for v, cell in layout["views"].items() for k, p in cell["marks"].items()
    ]

    def design(z):
        quantities = np.clip(start + span * z, lo, hi)
        return {**body, **dict(zip(dims, quantities.tolist()))}

    def marks(shape):
        if not observations:
            return np.empty(0)
        points = measure.markers(shape, cfg["face"], cfg["sculpt"], cfg["outfit"]["sleeve"])
        out = []
        for v, k, cell, p in observations:
            mid, top, floor = cell["origin"]
            pred = measure.project(points[k], v, cell, shape["height"])
            if v == "front" and p[0] < mid:
                pred[0] = 2 * mid - pred[0]
            out.append(1000.0 * (pred - p) / (floor - top))
        return np.asarray(out).ravel()

    def parameters(shape):
        pts = evaluate(shape)
        samples = [image.match(pts, cloud) for image in images]
        scores = {image.view: q[0] for image, q in zip(images, samples)}
        count = {image.view: len(q[1]) for image, q in zip(images, samples)}
        residual = marks(shape)
        record = dict(
            outline=scores,
            matched=count,
            mean=float(np.mean(list(scores.values()))),
            marks_rms=float(np.linalg.norm(residual) / np.sqrt(max(1, len(observations)))),
        )
        return record, samples

    def estimate(z, samples):
        vertices = np.unique(np.concatenate([item[1].ravel() for item in samples]))
        sparse = cloud.sample(vertices)
        edges = [np.searchsorted(vertices, item[1]) for item in samples]
        base = sparse(design(z))

        def residual(point):
            shape = design(point)
            delta = sparse(shape) - base
            values = []
            for image, (_, _, t, normal, target), ids in zip(images, samples, edges):
                move = delta[:, image.index] * [image.scale, -image.scale]
                pred = move[ids[:, 0]] * (1 - t[:, None]) + move[ids[:, 1]] * t[:, None]
                error = np.sum(pred * normal, axis=1) * image.weight - target
                # Cauchy weights suppress isolated sources such as fingers
                # or a gap between two blades of a skirt.
                certainty = 1 / np.sqrt(1 + (target / 7) ** 2)
                values.append(error * certainty * np.sqrt(500 / len(error)))
            return np.concatenate([*values, 3.0 * marks(shape), point * 22.0])

        current = residual(z)
        delta = 1.0e-4 * np.eye(len(z))
        jac = np.column_stack([(residual(z + d) - current) * 1.0e4 for d in delta])
        return np.linalg.lstsq(jac, -current, rcond=None)[0]

    point = zero
    before, samples = parameters(body)
    current = before
    if min(before["outline"].values()) < 0.46:
        raise ValueError("The body and drawing do not align. Check the pose and guide origins first.")
    trace = []
    for _ in range(rounds):
        change = estimate(point, samples)
        accepted = False
        for fraction in (1.0, 0.55, 0.20):
            attempt = np.clip(point + fraction * change, low, high)
            if np.linalg.norm(attempt - point) < 0.002:
                break
            draft = {k: round(v, 6) if k in dims else v for k, v in design(attempt).items()}
            measured, observed = parameters(draft)
            if (
                measured["mean"] > current["mean"] + 0.00015
                and all(value >= before["outline"][k] - 0.004 for k, value in measured["outline"].items())
                and measured["marks_rms"] <= max(before["marks_rms"] + 1.7, 3.4)
            ):
                current, samples = measured, observed
                trace.append(measured)
                point = attempt
                accepted = True
                break
        if not accepted:
            break
    result = {k: round(v, 6) if len(trace) and k in dims else v for k, v in design(point).items()}
    fitted = resolve({**cfg, "body": result})
    report = dict(
        applied=bool(trace),
        before=before,
        after=current,
        accepted=trace,
        drawing_sha256=digest(drawing),
        adjustments={k: result[k] for k in dims if result[k] != body[k]},
        scope="Sampled mesh projections below face height. Back view withheld. No edits to clumps or facial controls. Final renders in comparison.json.",
    )
    from .portrait import guard

    policy = guard(cfg, fitted, layout, requested=bool(trace))
    if policy:
        report["protection"] = policy
        if policy["blocked"]:
            report.update(applied=False, proposal=current, after=before)
            return cfg, report
    return fitted, report
