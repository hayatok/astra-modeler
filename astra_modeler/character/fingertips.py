# SPDX-License-Identifier: GPL-3.0-or-later
"""Fit only known fingertip coordinates. The result is an editable proposal, never an automatic edit."""

from fnmatch import fnmatchcase

import numpy as np

from ..observe import dump, fresh
from ..spec import boolean_flags, keys, number, read
from .construct import protected_part, read_character, require_pristine
from .geometry import Frame
from .hands import NAMES, POSES, WRIST_BOUNDS, Cage, hand_options, placement, wrist
from .profiles import filters
from .solve import minimize


def _pose(x):
    data = dict(
        curl=x[:5].tolist(),
        spread=float(x[5]),
        opposition=float(x[6]),
        turn=x[7:10].tolist(),
        size=float(x[10]),
    )
    if len(x) > 11:
        data["wrist"] = x[11:14].tolist()
    return data


def fit(
    row,
    side,
    targets,
    resize=False,
    rotation_limit=36.0,
    regularity=0.018,
    wrist_limit=0.0,
    size_limit=0.12,
    projected=None,
):
    """Damped local least squares with bounds and a weak preference for the starting pose."""
    kind = row.get("part")
    if kind not in ("hand", "hands", "figure") or side not in ("L", "R"):
        raise ValueError("Fit the L or R hand of a hand, hands or figure assembly")
    hand = row.get("hand", row.get("hands", {}))
    if kind == "hand" and hand.get("side", "L") != side:
        raise ValueError("This assembly has only one hand. Check its side.")
    current = hand_options(hand, side)
    keys(targets, (*NAMES, "Wrist"), location="fingertip targets")
    if "Wrist" in targets and not wrist_limit:
        raise ValueError("Give a positive wrist_limit for a Wrist target")
    goal = np.full((6, 3), np.nan)
    for i, key in enumerate((*NAMES, "Wrist")):
        if key not in targets:
            continue
        values = targets[key]
        if not isinstance(values, list) or len(values) != 3 or all(q is None for q in values):
            raise ValueError("A fingertip needs [x,y,z]. Use null for an unknown axis.")
        goal[i] = [np.nan if v is None else number(v) for v in values]
    mask = np.isfinite(goal)
    if projected is None and not mask[:5].any():
        raise ValueError("Supply at least one fingertip target")
    scale = row.get("scale", 1)
    frame = Frame({}, "draft").child(
        at=row.get("origin", [0, 0, 0]), rotate=row.get("rotate", [0, 0, 0]), scale=scale
    )
    inverse = np.linalg.inv(frame.basis)
    fields = [
        field
        for patterns, field, _ in filters(row.get("profiles", []))
        if any(fnmatchcase(f"Hand.{side}.Skin", p) for p in patterns)
    ]
    initial = np.array(
        [
            *current.get("curl", POSES[current.get("pose", "relaxed")]),
            current.get("spread", 0.72),
            current.get("opposition", 0.49),
            *current.get("turn", [0, 0, 0]),
            current.get("size", 1.0),
        ],
        float,
    )
    unit = np.array([0.41] * 5 + [0.5, 0.56, 23.0, 23.0, 29.0, 0.095])
    allowance = size_limit if resize else 0.0
    bounds = np.array(
        [
            [0.0] * 5
            + [0.19, 0.0, *list(initial[7:10] - rotation_limit), max(0.78, initial[-1] - allowance)],
            [1.0] * 5
            + [1.5, 1.0, *list(initial[7:10] + rotation_limit), min(1.22, initial[-1] + allowance)],
        ]
    )
    if wrist_limit:
        if kind != "figure":
            raise ValueError("Only a full figure has adjustable sleeve and wrist positions")
        start = np.asarray(wrist(1, current.get("wrist")))
        initial = np.r_[initial, start]
        unit = np.r_[unit, [0.098, 0.127, 0.108]]
        bounds = np.column_stack(
            (bounds, np.clip([start - wrist_limit, start + wrist_limit], *WRIST_BOUNDS))
        )

    def forward(step):
        x = np.clip(initial + unit * step, *bounds)
        f = placement(frame, kind, side, {**current, **_pose(x)})
        cage = Cage(x[:5], x[5], x[6], landmarks=True)
        cage.palm()
        points = f.world([*(cage.tips[name] for name in NAMES), [0, 0, 0]])
        for field in fields:
            points = frame.world(field((points - frame.offset) @ inverse.T))
        return points

    def residual(step):
        if projected is not None:
            return np.r_[projected(forward(step)) / scale, regularity * step]
        delta = (forward(step) - goal) / scale
        delta[5] *= 1.6
        return np.r_[delta[mask], regularity * step]

    first = forward(np.zeros(len(initial)))
    params, improvements = minimize(initial, bounds, unit, residual)
    after = forward((params - initial) / unit)

    if projected is not None:
        return _pose(params), improvements

    def rms(points):
        return float(np.sqrt(np.mean((points - goal)[:5][mask[:5]] ** 2)))

    return dict(
        side=side,
        observations=int(mask[:5].sum()),
        accepted_steps=improvements,
        wrist=dict(before=first[5].tolist(), after=after[5].tolist(), target=targets.get("Wrist")),
        initial=_pose(initial),
        bounds=[_pose(b) for b in bounds],
        before_rms=rms(first),
        after_rms=rms(after),
        settings=_pose(params),
        tips={
            key: dict(before=a.tolist(), after=b.tolist(), target=targets.get(key))
            for key, a, b in zip(NAMES, first, after)
        },
    )


def propose(row, guide):
    keys(
        guide,
        ("L", "R", "resize", "rotation_limit", "regularity", "wrist_limit", "size_limit"),
        location="fingertip guide",
    )
    boolean_flags(guide, "resize")
    if "size_limit" in guide and not guide.get("resize", False):
        raise ValueError("Use resize=true to enable size_limit")
    sides = [s for s in "LR" if s in guide]
    if not sides:
        raise ValueError("Name one or both hand sides L and R")
    fits = [
        fit(
            row,
            side,
            guide[side],
            guide.get("resize", False),
            number(guide.get("rotation_limit", 36), 0, 85, "rotation_limit"),
            number(guide.get("regularity", 0.018), 0.001, 0.4, "regularity"),
            number(guide.get("wrist_limit", 0), 0, 0.45, "wrist_limit"),
            number(guide.get("size_limit", 0.12), 0, 0.44, "size_limit"),
        )
        for side in sides
    ]
    if not any(r["accepted_steps"] for r in fits):
        raise ValueError("No better local fit found. Check the side and coordinate system.")
    patch = dict(name=row["name"], update=True)
    if row["part"] == "hand":
        patch["hand"] = fits[0]["settings"]
    else:
        old = row.get("hands", {})
        patch["hands"] = {r["side"]: {**old.get(r["side"], {}), **r["settings"]} for r in fits}
    focus = [row["name"] + ".Hand." + s + ".*" for s in sides]
    candidate = dict(character=[patch])
    variants = dict(
        variants=[dict(id="pose", **candidate)],
        focus=focus,
        views=["front", "right", "iso"],
        size=320,
        padding=1.65,
    )
    return dict(
        measurements=fits,
        recipe=candidate,
        variants=variants,
        note="RMS uses specified world coordinates on fingertip guides only. Wrist is reported separately. "
        "Null axes are unconstrained. Preview and check collisions before saving.",
    )


def run(context, args, out):
    from ..diagnostics import evaluate
    from ..motion import Changes, execute
    from ..projection import Camera, World
    from ..spec import Project

    root, data = read_character(context, args.name)
    guide = read(args.guide)
    if not isinstance(guide, dict):
        raise ValueError("Expected a fingertip guide object")
    context.view_layer.update()
    for key in data["objects"]:
        if any(side in guide and key.startswith(f"{args.name}.Hand.{side}.") for side in ("L", "R")):
            require_pristine(protected_part(context, root, args.name, key))
    report = propose(data["recipe"], guide)
    # Frame each hand independently using both actual meshes, including tips, thumb and nails.
    # A world-space frame across two outstretched arms leaves too few pixels to judge a pose.
    before = World(context, paint=False)
    focus = report["variants"]["focus"]
    sources = {key: before.group(before.resolve(key)).points for key in focus}
    frames = []
    with Changes(context) as txn:
        execute(context, txn, Project(), report["recipe"], out.parent)
        after = World(context, paint=False)
        report["proposed_checks"] = evaluate(
            after, [dict(id="skin_and_nails", kind="self", target=focus, limit=100000)]
        )
        for key, r in zip(focus, report["measurements"]):
            direction = 1 if r["side"] == "L" else -1
            pts = np.vstack((sources[key], after.group(after.resolve(key)).points))
            span = 1.23 * np.linalg.norm(np.ptp(pts, axis=0))
            for view in ["front", dict(yaw=direction * 72, pitch=-12)]:
                camera = Camera.fit(
                    pts, view, size=352, span=span, distance=max(10.0, 24 * data["recipe"].get("scale", 1))
                )
                frames.append(dict(**camera.record(), focus=key))
    report["variants"] = dict(variants=report["variants"]["variants"], frames=frames)
    with fresh(out) as folder:
        dump(folder / "fit.json", report)
        dump(folder / "recipe.json", report["recipe"])
        dump(folder / "variants.json", report["variants"])
    return dict(
        model=root.name,
        fit=str(out / "fit.json"),
        variants=str(out / "variants.json"),
        measurements=[
            {k: r[k] for k in ("side", "observations", "before_rms", "after_rms")}
            for r in report["measurements"]
        ],
    )
