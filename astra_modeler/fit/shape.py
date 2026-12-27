# SPDX-License-Identifier: GPL-3.0-or-later
"""Small model-space probes for eye and fringe contours. Never alter a production mesh."""

from copy import deepcopy
from dataclasses import dataclass
from fnmatch import fnmatchcase

import numpy as np

from ..character import profiles
from ..character.drawing import CONTROLS
from ..character.face import face
from ..character.geometry import Frame
from ..character.hair import fringe
from ..character.materials import palette
from ..character.pose import pose
from ..projection import Camera, Geometry, triangle_tree
from ..studio.design import sculpt
from . import progress, proposal
from .proposal import IRISES

# Maximum changes per round. Every transverse motion preserves the existing Y value.
EYES = {"spacing": 0.04, "eye_height": 0.015, "iris": 0.155, "openness": 0.22, "eyes": 0.105, "tilt": 0.018}
HAIR = (("tip", 0, 0.055), ("tip", 2, 0.055), ("width", None, 0.215), ("bend", 0, 0.036))


@dataclass(frozen=True)
class Control:
    key: str
    step: float
    interval: tuple
    default: float
    axis: object = None
    lock: str = ""

    def source(self, row):
        if self.lock:
            return row.get("hair", {}).get("locks", {}).get(self.lock, {})
        return row.get("face", {})

    def get(self, row):
        data = self.source(row)
        if self.axis is not None:
            return data.get(self.key, [0] * self.length)[self.axis]
        return data.get(self.key, self.default)

    @property
    def length(self):
        return 3 if self.lock else 2

    def change(self, row, dst, value):
        if self.lock:
            group = dst.setdefault("hair", {}).setdefault("locks", {}).setdefault(self.lock, {})
        else:
            group = dst.setdefault("face", {})
        if self.axis is None:
            group[self.key] = value
        else:
            prior = self.source(row).get(self.key, [0] * self.length)
            group.setdefault(self.key, list(prior))[self.axis] = value

    def limits(self, row):
        lo, hi = self.interval
        if self.lock and self.axis is not None:
            old = self.source(row).get(self.key, [0, 0, 0])
            radius = np.sqrt(max(0, 0.32**2 - sum(v * v for i, v in enumerate(old) if i != self.axis)))
            lo, hi = -radius, radius
        return np.clip((np.array([lo, hi]) - self.get(row)) / self.step, -1, 1)


def controls(guide):
    if getattr(guide, "depth", False):
        from .depth import controls as depth_controls

        return depth_controls(guide)
    fitting = [t for t in guide.targets if t["role"] == "fit"]
    if guide.part == "hair":
        targets = [t for t in fitting if t["goal"] == "contour"]
        locks = [
            key
            for key in guide.locks
            if any(fnmatchcase("Hair." + key, pattern) for t in targets for pattern in t["match"])
        ]
        if not locks:
            raise ValueError("Choose a contour target that includes a selected fringe lock")
        return targets, [
            Control(k, s, (0.45, 1.55) if ax is None else (-0.32, 0.32), 1 if ax is None else 0, ax, lock)
            for lock in locks
            for k, ax, s in HAIR
        ]
    if guide.part != "eyes":
        raise ValueError("Shape fitting supports eyes or hair")
    pairs = {}
    for t in fitting:
        for iris in IRISES:
            prefix = iris.removesuffix("Iris")
            names = set(t["match"])
            if len(names) != len(t["match"]):
                raise ValueError("Do not repeat piece names within an eye mask")
            kind = None
            if names == {iris}:
                kind = "iris"
            elif names in ({iris, prefix + "Sclera"}, {iris, prefix + "Sclera", prefix + "Light*"}):
                kind = "opening"
            if kind:
                per_view = pairs.setdefault((t["ref"], kind), {})
                if iris in per_view:
                    raise ValueError("Use one fitting mask of each kind per eye in each view")
                per_view[iris] = t
    paired = [(k, v) for k, v in pairs.items() if len(v) == 2]
    if not any(k[1] == "iris" for k, v in paired):
        raise ValueError("Shape fitting needs paired left and right iris masks in one view")
    if len(paired) != len(pairs):
        raise ValueError("Pair both fitting eyes in the same view. Use guard for a single eye.")
    opening = any(k[1] == "opening" for k, _ in paired)
    active = guide.config.get("adjust") or [k for k in EYES if opening or k not in ("eyes", "tilt")]
    if not opening and any(k in active for k in ("eyes", "tilt")):
        raise ValueError("Use paired eye opening masks to fit size and tilt")
    chosen = []
    for k in active:
        if k == "gaze":
            chosen.extend(Control(k, 0.18, (-1, 1), 0, i) for i in [0, 1])
        else:
            default, lo, hi, _ = (1, 0.78, 1.15, 0) if k == "iris" else CONTROLS[k]
            chosen.append(Control(k, EYES[k], (lo, hi), default))
    return [t for k, pair in paired for t in pair.values()], chosen


def patch(row, controls, delta, previous=None):
    if len(controls) != len(delta) or not np.isfinite(delta).all():
        raise ValueError("Invalid shape response")
    result = deepcopy(previous or {})
    for key, d in zip(controls, delta):
        value = key.get(row)
        lo, hi = key.interval
        proposed = round(float(np.clip(value + key.step * d, lo, hi)), 6)
        if abs(proposed - value) > 1e-6:
            key.change(row, result, proposed)
    locks = result.get("hair", {}).get("locks", {})
    for name, items in list(locks.items()):
        for k in ("tip", "bend"):
            if k not in items:
                continue
            before = np.array(row.get("hair", {}).get("locks", {}).get(name, {}).get(k, [0, 0, 0]), float)
            move = np.array(items[k]) - before
            distance = np.linalg.norm(move)
            if distance < 1e-8:
                continue
            direction = move / distance
            projection = float(before @ direction)
            limit = np.sqrt(max(0, 0.32**2 - before @ before + projection**2)) - projection
            value = before + direction * max(0, min(distance, 0.06 - 2e-6, limit - 2e-6))
            items[k] = [round(float(v), 6) if move[j] else before[j].item() for j, v in enumerate(value)]
            if np.linalg.norm(items[k]) > 0.32 or np.linalg.norm(np.subtract(items[k], before)) < 1e-6:
                if k in (previous or {}).get("hair", {}).get("locks", {}).get(name, {}):
                    items[k] = before.tolist()
                else:
                    del items[k]
        if not items:
            del locks[name]
    if "hair" in result and not locks:
        del result["hair"]
    return result


def partial(row, eyes, *, sides=(), strands=()):
    """Rebuild only the responsive head pieces in the same construction and pose frames."""
    g = Frame(palette(row), row.get("quality", "studio")).child(
        at=row.get("origin", [0, 0, 0]), rotate=row.get("rotate", [0, 0, 0]), scale=row.get("scale", 1)
    )
    head = g.child(at=(0, 0, 8.90 if row.get("part") == "figure" else 0))
    if eyes:
        face(head.child("Face"), row.get("face", {}))
    else:
        hair = row.get("hair", {})
        a = head.child("Hair", scale=[hair.get("width", 1), 1, 1])
        a.lock_edits.update(hair.get("locks", {}))
        fringe(a, hair.get("part", 0), hair.get("bangs", 1), hair.get("sweep", 0), hair.get("shine", 0.68))
        if sides or strands:
            from ..character.hair import guide as strand
            from ..character.hair import temple

            for sign, side in ((-1, "R"), (1, "L")):
                if side in sides:
                    temple(a.child(side, scale=[sign, 1, 1]), sign, hair.get("shine", 0.68))
            for i in sorted(strands):
                strand(a.child(f"Custom{i + 1:02d}"), hair["guides"][i])
    for profile in row.get("profiles", []):
        patterns = profile["match"]
        if isinstance(patterns, str):
            patterns = [patterns]
        matches = [pattern for pattern in patterns if any(fnmatchcase(k, pattern) for k in g.pieces)]
        if matches:
            profiles.apply(g, [dict(profile, match=matches)])
    if "art" in row:
        sculpt(g, row, face_only=True)
    if row.get("part") in ("portrait", "figure"):
        pose(g, row)
    return g.pieces


@dataclass
class Probe:
    name: str
    points: np.ndarray
    tris: np.ndarray

    @property
    def tree(self):
        return triangle_tree(self.points, self.tris)


class Window:
    """Cache the fixed occluder along each ray. Superseded meshes are never retained."""

    def __init__(self, guide, t, observed, names, static, moving, distance, unit):
        self.key = t["id"]
        self.iris = len(t["match"]) == 1 and t["match"][0] in IRISES
        target = guide.masks[self.key]
        support = guide.valid[self.key]
        cam = Camera(**guide.frames[t["ref"]]["camera"], distance=distance)
        self.camera = cam
        positions = np.nonzero(target | observed)
        if not positions[0].size:
            raise ValueError("No usable contour in the fitting region")
        pad = int(np.clip(round(0.036 * cam.scale * unit), 5, 48))
        lower = np.maximum(np.min(positions, axis=1) - pad, 0)
        upper = np.minimum(np.max(positions, axis=1) + 1 + pad, observed.shape)
        width = 384 if getattr(guide, "depth", False) else 192
        step = max(1, int(np.ceil(max(upper - lower) / width)))
        self.stride = step
        ya, xa = lower
        yb, xb = upper
        rect = np.s_[ya:yb:step, xa:xb:step]
        x, y = t["roi"][:2]
        self.target = target[rect].copy()
        self.valid = support[rect].copy()
        self.original = observed[rect].copy()
        self.spec = dict(
            id=self.key, ref=t["ref"], solid=guide.part == "eyes", scale=cam.scale * unit / step
        )
        if getattr(guide, "depth", False):
            self.spec["depth"] = "angled" if self.key in guide.depth_votes else "front"
        yy, xx = np.mgrid[ya:yb:step, xa:xb:step]
        self.pixels = np.column_stack([xx.ravel() + x, yy.ravel() + y])

        def flags(keys):
            return np.array([any(fnmatchcase(k, pat) for pat in t["match"]) for k in keys])

        self.moving = flags(moving)
        self.depth = np.full(len(self.pixels), np.inf, np.float32)
        self.back = np.zeros(len(self.pixels), bool)
        if static is not None:
            hits, self.depth = cam.rays(static.tree, pixels=self.pixels)
            self.back = (hits >= 0) & flags(names)[static.owners(hits)]

    def project(self, mesh):
        hits, depth = self.camera.rays(mesh.tree, pixels=self.pixels)
        front = (hits >= 0) & (depth < self.depth)
        result = np.where(front, self.moving[mesh.owners(hits)], self.back)
        return result.reshape(self.valid.shape) & self.valid


class Study:
    """Preview bounded finite differences on generated geometry, and remeasure real candidates separately."""

    def __init__(self, world, row, guide, models):
        self.face_mesh = guide.part != "hair"
        self.depth = getattr(guide, "depth", False)
        self.centers = []
        targets, self.controls = controls(guide)
        names = {n.removeprefix(row["name"] + "."): n for n in world.scene.names}
        locks = {"Hair." + c.lock for c in self.controls}
        partial_names = [
            k
            for k in names
            if (k.startswith("Face.") if self.face_mesh else k.removesuffix("Fork") in locks)
        ]
        self.sizes = {k: len(world.surface(names[k]).points) for k in partial_names}
        self.tris = {k: world.surface(names[k]).tris for k in partial_names}
        static_names = [k for k in names if k not in self.tris]
        static = world.group(names[k] for k in static_names) if static_names else None
        self.windows = []
        for t in targets:
            distance = world.distance(guide.frames[t["ref"]]["camera"]["center"])
            self.windows.append(
                Window(
                    guide,
                    t,
                    models[t["id"]],
                    static_names,
                    static,
                    partial_names,
                    distance,
                    row.get("scale", 1),
                )
            )

    def project(self, row):
        parts = partial(row, self.face_mesh)
        if not self.tris or any(
            k not in parts or len(parts[k].points) != size for k, size in self.sizes.items()
        ):
            raise ValueError("Probe changed the generated topology. Use a smaller set of controls.")
        mesh = Geometry([Probe(name=k, points=parts[k].points, tris=tris) for k, tris in self.tris.items()])
        return [w.project(mesh) for w in self.windows]

    def changes(self, before, after):
        """Comparable values in the authored recipe, including implicit defaults."""
        result = []
        for c in self.controls:
            a, b = c.get(before), c.get(after)
            if a != b:
                result.append(dict(key=c.key, axis=c.axis, lock=c.lock, before=a, after=b))
        return result

    def mismatch(self, images):
        """Use a cheap normalized area loss for initialization and internal line search only."""
        by_view = {}
        for w, m in zip(self.windows, images):
            n = np.count_nonzero(w.target | m)
            loss = np.count_nonzero(w.target ^ m) / max(n, 1)
            by_view.setdefault(w.spec["ref"], []).append(loss)
        return float(np.mean([np.mean(v) for v in by_view.values()]))

    def solve(self, row, backend, guide, parent):
        """Relinearize the observed contour at a finer scale without accumulating control limits."""
        from ..studio.options import proposed

        self.centers = []
        part = guide.part
        controls = [c for c in self.controls if np.ptp(c.limits(row)) > 0.025]
        if not controls:
            return None, {}, "at_control_limit"
        box = np.array([c.limits(row) for c in controls])
        try:
            base = self.project(row)
        except ValueError:
            return None, {}, "shape_projection_changed"
        if any(
            w.original is not None and np.sum(w.original != m) > max(5, 0.018 * np.sum(m | w.original))
            for w, m in zip(self.windows, base)
        ):
            return None, {}, "shape_projection_changed"
        for w in self.windows:
            w.original = None

        step = np.zeros(len(controls))
        loss = self.mismatch(base)
        details = dict(probes=0, refinements=0, tracked=False)

        def try_step(d):
            nonlocal step, base, loss
            edit = patch(row, controls, d)
            if not edit:
                return False
            candidate = proposed(row, part, edit)
            try:
                model = self.project(candidate)
            except ValueError:
                return False
            value = self.mismatch(model)
            if value >= loss - 1e-6:
                return False
            step = np.array([(c.get(candidate) - c.get(row)) / c.step for c in controls])
            base, loss = model, value
            return True

        if not self.face_mesh and not self.depth:
            seed, error = proposal.flow_step(row, guide, parent["targets"])
            if not error:
                trial = proposal.bounded(row, seed, 1, lateral=True)
                if trial:
                    start = proposed(row, part, trial)
                    initial = np.array([(c.get(start) - c.get(row)) / c.step for c in controls])
                    details["tracked"] = try_step(np.clip(initial, *box.T))

        radii = (0.42, 0.225, 0.14)
        for level, radius in enumerate(radii):
            if loss < (1e-5 if self.depth else 0.004):
                break
            # Evaluate a centered difference in the original, bounded control domain.
            remaining = box - step[:, None]
            remaining[:, 0] = np.minimum(remaining[:, 0], 0)
            remaining[:, 1] = np.maximum(remaining[:, 1], 0)
            probes = np.clip(remaining, -radius, radius)
            probes[np.abs(probes) < 0.012] = 0
            masks = [[w.target, m] for w, m in zip(self.windows, base)]
            for i, steps in enumerate(probes):
                progress.publish(
                    (level + i / len(probes)) / len(radii),
                    f"Projecting contours {level + 1}/{len(radii)} · {i + 1}/{len(probes)}",
                )
                for d in steps:
                    other = base
                    if d:
                        trial = step.copy()
                        trial[i] += d
                        change = patch(row, controls, trial)
                        try:
                            other = self.project(proposed(row, part, change) if change else row)
                        except ValueError:
                            # A degenerate response on either side invalidates this local derivative.
                            return None, details, "invalid_shape_probe"
                        details["probes"] += 1
                    for samples, m in zip(masks, other):
                        samples.append(m)
            if self.face_mesh and not self.depth and not details["refinements"]:
                self.centers = center_responses(self.windows, masks, probes)
            arrays = dict(box=remaining, probes=probes)
            for i, w in enumerate(self.windows):
                if self.depth:
                    # Motion of a different lock through an occluding edge is not
                    # evidence for the hidden lock's own depth.
                    seen = {
                        f for p in guide.depth_info["pairs"] if p["angled"] == w.key for f in p["features"]
                    }
                    w.spec["observed"] = [not c.lock or c.lock in seen for c in controls]
                arrays["valid" + str(i)] = w.valid
                arrays["m" + str(i)] = np.stack(masks[i])
            data = backend.solve([w.spec for w in self.windows], arrays)
            details["support"] = data["support"]
            if self.depth:
                details["angled_support"] = data["angled_support"]
                details["controls"] = [".".join(filter(None, (c.lock, c.key))) for c in controls]
            values = data["step"]
            if values is None:
                if (self.face_mesh or self.depth) and not step.any():
                    return None, details, "no_shape_response"
                break
            delta = np.asarray(values, float)
            if (
                delta.shape != step.shape
                or not np.isfinite(delta).all()
                or (delta < remaining[:, 0]).any()
                or (delta > remaining[:, 1]).any()
            ):
                raise ValueError("Invalid contour response")
            delta[np.abs(delta) < 0.012] = 0
            if not delta.any() or not (try_step(step + delta) or try_step(step + 0.5 * delta)):
                break
            details["refinements"] += 1
        if not step.any():
            return None, details, "no_shape_response"
        return (controls, step), details, None


def center_responses(windows, samples, probes):
    """Linearized changes to visible iris position in each calibrated crop."""
    out = []
    for w, stack in zip(windows, samples):
        if not w.iris or any(not m.any() for m in stack):
            continue
        features = (
            np.array([[*np.mean(np.argwhere(m), axis=0)[::-1], np.sqrt(m.sum() / np.pi)] for m in stack])
            * w.stride
        )
        response = ((features[3::2] - features[2::2]) / np.ptp(probes, axis=1)[:, None]).T
        out.append((w.key, response))
    return out


def anchor(row, controls, step, responses, parent, trial):
    """Preserve uncertain iris positions while changing the opening.

    A one-pixel translation in both axes spans a disk of radius sqrt(2). Prefer the
    shortest displacement compatible with this uncertainty. Only use measured centers
    to constrain the response, never to bypass the actual stability checks.
    """
    blocks = []
    differences = []
    for key, response in responses:
        before = parent["targets"][key]
        after = trial["targets"][key]
        if before["warnings"] or after["status"] != "measured" or after["warnings"]:
            continue
        delta = np.array(before["delta_px"])
        distance = np.linalg.norm(delta)
        correction = np.array(after["delta_px"]) - delta * min(1.0, np.sqrt(2) / max(1e-6, distance))
        # Keep the area response close to the measured goal even where size and opening covary.
        area = np.sqrt(before["target_pixels"] / np.pi) - np.sqrt(after["model_pixels"] / np.pi)
        w = min(1.0, 1.0 / max(1e-6, distance) ** 2)
        weight = np.array([w, w, 0.35])
        blocks.append(response * weight[:, None])
        differences.append(np.array([*correction, area]) * weight)
    if not blocks:
        return step
    J = np.vstack(blocks)
    b = np.concatenate(differences)
    change = np.linalg.solve(J.T @ J + np.eye(len(step)) * 0.4**2, J.T @ b)
    return np.clip(step + change, *np.array([c.limits(row) for c in controls]).T)


def retreat(tested, amount, limit):
    """Predict a conservative fraction from observed loss. The complete model is still tested."""
    loss = max((c["max_visibility_loss"] for t, _ in tested for c in t["comparisons"]), default=0)
    if loss > limit and limit > 0:
        return amount * min(0.80, max(0.16, 0.82 * limit / loss))
    return amount * 0.5


def alternatives(row, guide, parent, iteration, solved, tried, measure):
    """Offer smaller or anchored changes. Reconstruct and validate even the fallback edits."""
    variables, step = solved
    accepted = []
    initial = tried[0][0]
    limit = guide.limits["visibility_loss"]

    def check(label, move):
        edit = patch(row, variables, move, parent["patch"])
        if not edit or edit == parent["patch"]:
            return []
        items = measure([dict(id=f"r{iteration}-{label}", patch=edit)])
        accepted.extend((t, recipe) for t, recipe in items if t["eligible"])
        return items

    if (
        guide.part == "eyes"
        and not getattr(guide, "depth", False)
        and not initial["eligible"]
        and any(
            reason.startswith(("shift_sensitive", "overlap_loss:", "regression:"))
            for reason in initial["reasons"]
        )
    ):
        fixed = anchor(row, variables, step, guide.shape_study.centers, parent, initial)
        if np.max(np.abs(fixed - step)) > 0.01:
            anchored = check("anchored", fixed)
            if not accepted and anchored:
                check("anchored-small", fixed * retreat(anchored, 1.0, limit))
    amount = 1.0
    for label in ("reduced", "small"):
        amount = retreat(tried, amount, limit)
        tried = check(label, amount * step)
        if accepted or not tried:
            break
    if guide.part == "hair" and not getattr(guide, "depth", False) and not initial["eligible"]:
        seed, issue = proposal.flow_step(row, guide, parent["targets"])
        if not issue:
            for label, amount in (("tips", 1), ("tips-half", 0.5)):
                trial = proposal.bounded(row, seed, amount, lateral=True)
                if trial:
                    from ..studio.options import proposed

                    sample = proposed(row, "hair", trial)
                    tip = np.array([(c.get(sample) - c.get(row)) / c.step for c in variables])
                    check(label, np.clip(tip, -1, 1))
                    if accepted:
                        break
    return accepted
