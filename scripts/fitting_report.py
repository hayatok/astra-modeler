# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproduce the Jewel example. Use Blender -b --factory-startup --disable-autoexec -P ... -- BEFORE AFTER OUTPUT [UNADJUSTED]."""

import json
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from astra_modeler.atelier import audit, dressing, pose, strand  # noqa: E402
from astra_modeler.scene import local_vertices  # noqa: E402

REGIONS = {
    "sleeves": ("underarm", ["Arm.R.Blouse", "Arm.L.Blouse"]),
    "top": ("shoulder", ["Uniform.Top"]),
    "belt": ("waist", ["Shorts.Belt"]),
    "trim": (
        "shoulder",
        [
            "Uniform.Binding",
            "Arm.L.Lace0",
            "Arm.R.Lace0",
            "Uniform.Side0.L",
            "Uniform.Side0.R",
            "Uniform.Side1.L",
            "Uniform.Side1.R",
        ],
    ),
}


def sample(ctx, arm, parts, preset, masks):
    pose.set_pose(arm, preset)
    with audit.surfaces_only(ctx, parts):
        deps = ctx.evaluated_depsgraph_get()
        body = audit.Surface(parts["Body.Skin"], deps)
        stats = {"body_self_pairs": len(body.self_hits())}
        for group, (zone, names) in REGIONS.items():
            gaps = []
            cross = selfhit = 0
            for name in names:
                obj = parts[name]
                surface = audit.Surface(obj, deps)
                # Freeze part, row and station indices on the reference. Tailoring
                # moves the armhole in design space, so reselecting after an edit
                # could simply drop the larger excursions from the comparison.
                if name not in masks:
                    masks[name] = dressing.influence(strand.checked_design(obj), zone, "both") > 0.2
                select = masks[name]
                if len(surface.xyz) != len(select):
                    raise ValueError("Use the same pattern topology and density for " + name)
                for v in surface.xyz[select]:
                    q, normal, _, _ = body.tree.find_nearest(v)
                    gaps.append(float(np.dot(v - q, normal) * 1000))
                cross += sum(
                    any(select[i] for i in surface.tris[b]) for _, b in body.tree.overlap(surface.tree)
                )
                selfhit += len(surface.self_hits())
            arr = np.asarray(gaps)
            stats[group] = dict(
                n=len(arr),
                below_0_1mm=int((arr < -0.1).sum()),
                below_1mm=int((arr < -1).sum()),
                worst_mm=round(min(gaps), 3),
                pairs=cross,
                self_pairs=selfhit,
            )
        return stats


def measure(path, masks):
    ctx = bpy.context
    bpy.ops.wm.open_mainfile(filepath=str(path.resolve()), use_scripts=False)
    arm, parts = audit.members(ctx.scene)
    report = audit.read_stage(ctx.scene)
    if report["name"] != "Jewel" or report["settings"]["quality"] != "game":
        raise ValueError("Use the concert example and the same design")
    pins = local_vertices(parts["Hair.Slide.Pin"].data).copy()
    api = strand.snapshot(ctx)
    roots = {k: row["root_m"] for k, row in api["locks"].items()}
    wing = np.vstack([row["vertices_m"] for row in api["locks"]["RWing"]["sections"]])
    metrics = dict(
        quality=report["settings"]["quality"],
        joints=len(arm.data.bones),
        passes=[p["id"] for p in report["settings"].get("adjustments", [])],
        poses={p: sample(ctx, arm, parts, p, masks) for p in pose.ARM_POSES},
        other_poses={p: sample(ctx, arm, parts, p, masks) for p in ("wave", "bend")},
    )
    metrics["recipe"] = report["settings"]
    return metrics, pins, roots, wing


def main(before, after, output, unadjusted=None):
    masks = {}
    a, pina, ra, wa = measure(before, masks)
    b, pinb, rb, wb = measure(after, masks)

    def signature(record):
        values = record.pop("recipe")
        values.pop("adjustments", None)
        return values

    expected = signature(a)
    if signature(b) != expected:
        raise ValueError("Choose identical input recipes before the finishing pass")
    if ra.keys() != rb.keys() or wa.shape != wb.shape:
        raise ValueError("Choose matching designs and mesh density")
    roots = np.array([np.linalg.norm(np.array(ra[k]) - rb[k]) for k in ra])
    hair = dict(
        count=len(ra),
        pin_unchanged=bool(np.array_equal(pina, pinb)),
        roots_under_1um=int((roots < 1.0e-6).sum()),
        max_root_mm=round(float(roots.max() * 1000), 6),
        wing_xyz_max_mm=(abs(wa - wb).max(0) * 1000).round(6).tolist(),
    )
    data = dict(
        format="astra-example-fit-1",
        blender=bpy.app.version_string,
        source="Jewel game / concert",
        before=a,
        after=b,
        hair=hair,
        metric="Nearest body triangle, outward normal distance in mm. Regional mask > 0.2 frozen on the before model. Counts are sampled vertices, not visible defects. Ink hulls excluded.",
        groups=REGIONS,
        visual="pending",
    )
    if unadjusted is not None:
        baseline, pins, roots, wing = measure(unadjusted, masks)
        if (
            signature(baseline) != expected
            or roots.keys() != ra.keys()
            or wa.shape != wing.shape
            or baseline["passes"]
        ):
            raise ValueError("Choose the same design without adjustments for the intermediate comparison")
        data["unadjusted"] = baseline
    with output.open("x", encoding="utf8") as f:
        f.write(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


if __name__ == "__main__":
    main(*(Path(name) for name in sys.argv[sys.argv.index("--") + 1 :]))
