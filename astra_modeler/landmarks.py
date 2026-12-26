# SPDX-License-Identifier: GPL-3.0-or-later
"""Combine corresponding image annotations without silently filling in depth."""

from collections import defaultdict

import numpy as np

from .observe import dump
from .projection import Camera


def solve(records):
    """Solve a translation in world space. Pixels are weighted by stated tolerances.

    Repeated front views or a front/back pair do not constrain depth. Inferred
    views never overrule an original and never produce a mesh edit by themselves.
    """
    groups = defaultdict(list)
    for key, record in records.items():
        cam = Camera(**record["camera"])
        tolerance = record["contour"]["tolerance_px"]
        for m in record["markers"]:
            groups[m["label"]].append((key, m, cam, record["trust"], tolerance))

    results = []
    for label, all_rows in groups.items():
        authoritative = [r for r in all_rows if r[3] != "generated"]
        rows = authoritative or all_rows
        references = [r[0] for r in rows]
        inferred = [r[0] for r in all_rows if r[3] == "generated"]
        row = dict(label=label, references=references, generated=inferred, status="incomplete", delta=None)
        results.append(row)
        if len(set(references)) != len(references):
            row["status"] = "duplicate_label"
            continue
        targets = {(m["object"], m["vertex"], tuple(m["point"])) for _, m, *_ in rows}
        if len(targets) != 1:
            row["status"] = "different_targets"
            continue
        name, v, point = next(iter(targets))
        row.update(object=name, vertex=v, position=list(point))
        a = np.concatenate([cam.axes[:2] * cam.step[:, None] for _, m, cam, *_ in rows])
        b = np.concatenate([m["delta_px"] for _, m, *_ in rows])
        tol = np.asarray([t for *_, t in rows])
        weights = 1 / np.repeat(np.maximum(tol, 0.25), 2)
        vector, _, rank, values = np.linalg.lstsq(a * weights[:, None], b * weights, rcond=1e-7)
        row["rank"] = int(rank)
        if rank < 3:
            row.update(
                status="depth_ambiguous", hint="Supply a view approximately perpendicular to the first one."
            )
            if authoritative:
                row["request_hint"] = dict(depth_from=references[0], needs_primary_for_measurement=True)
            continue
        row["condition"] = float(values[0] / values[-1])
        if row["condition"] > 30:
            row["status"] = "unstable_angles"
            if authoritative:
                row["request_hint"] = dict(depth_from=references[0], needs_primary_for_measurement=True)
            continue
        residual = np.linalg.norm((a @ vector - b).reshape(-1, 2), axis=1)
        row["residual_px"] = {k: float(e) for k, e in zip(references, residual)}
        if np.any(residual > tol + 1e-5):
            row["status"] = "inconsistent"
            continue
        row["delta"] = vector.tolist()
        row["estimated_position"] = (vector + point).tolist()
        row["status"] = "resolved" if authoritative else "generated_only"
        if authoritative and name and v is None and np.linalg.norm(vector) > 1e-7:
            row["preview_recipe"] = dict(
                steps=[dict(targets="=" + name, move=vector.tolist(), links=False)]
            )
    return results


def write_landmarks(records, folder):
    results = solve(records)
    if results:
        dump(
            folder / "landmarks.json",
            dict(
                markers=results,
                note="World translations use known orthographic views. Inspect each suggestion and check the whole assembly.",
            ),
        )
    return results
