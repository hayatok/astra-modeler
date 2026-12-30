# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the visible oral aperture on the rig, independently of pigment and line hulls."""

import argparse
import json
import sys
from pathlib import Path

import bpy
import numpy as np

BASE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BASE))
from astra_modeler.atelier import audit, pose


def sample(surface, x, z):
    p = surface.tree.ray_cast((x, -1, z), (0, 1, 0))[0]
    return p[1] * 1000 if p is not None else float("inf")


def measure(parts, deps, rigorous):
    keys = [k for k in parts if k.startswith("Face.Lip.") or k == "Face.Head"]
    geo = {k: audit.Surface(parts[k], deps) for k in keys}
    head = geo["Face.Head"]
    mouth = geo["Face.Lip.Smile"]
    others = [s for k, s in geo.items() if k.startswith("Face.Lip.") and s is not mouth]
    # For each of 43 X sections find the actual opening in projection, sample
    # 31 equally spaced interior heights. Exclude corners and the ink rim.
    lo, hi = mouth.xyz.min(axis=0), mouth.xyz.max(axis=0)
    span = hi - lo
    test = dict(height_mm=round(span[2] * 1000, 3), width_mm=round(span[0] * 1000, 3))
    if rigorous:
        test["invalid"] = {k: [s.zero, len(s.self_hits())] for k, s in geo.items()}
        test["invalid"] = {k: v for k, v in test["invalid"].items() if any(v)}
    test["samples"] = 0
    test["exposed_skin"] = 0
    test["parts"] = sorted(k[9:] for k in keys if k.startswith("Face.Lip."))
    # Interpolate the projected upper and lower edges of the original grid
    # even when the upper arch and tongue are separate solid meshes.
    rows = 12
    shell = mouth.xyz[: len(mouth.xyz) // 2].reshape(-1, rows, 3)
    assert np.all(np.diff(shell[:, 0, 0]) > 0)
    for u in np.linspace(0.08, 0.92, 43):
        x = lo[0] + u * span[0]
        a, b = [np.interp(x, shell[:, k, 0], shell[:, k, 2]) for k in (0, -1)]
        if abs(u - 0.5) < 0.001:
            test["center_gap_mm"] = round(abs(b - a) * 1000, 3)
            z = (a + b) / 2
            test["vault_behind_upper_lip_mm"] = round(
                sample(mouth, x, z) - sample(geo["Face.Lip.Line"], x, a), 3
            )
            test["floor_behind_vault_mm"] = round(sample(head, x, z) - sample(mouth, x, z), 3)
        if abs(b - a) < 0.001:
            continue
        for z in np.linspace(a + 0.08 * (b - a), b - 0.08 * (b - a), 31):
            d = sample(mouth, x, z)
            if np.isfinite(d):
                test["samples"] += 1
                skin = sample(head, x, z)
                if skin < d and all(skin < sample(s, x, z) for s in others):
                    test["exposed_skin"] += 1
    return test


def check(source, rigorous):
    bpy.ops.wm.open_mainfile(filepath=str(source.resolve()), load_ui=False, use_scripts=False)
    ctx = bpy.context
    arm, parts = audit.members(ctx.scene)
    pose.set_pose(arm, "stand")
    shots = {}
    with audit.surfaces_only(ctx, parts):
        deps = ctx.evaluated_depsgraph_get()
        for key, values in [
            ("base", {}),
            ("slight", {"Joy": 0.18}),
            ("half", {"Joy": 0.50}),
            ("joy", {"Joy": 0.85, "Look.R": 0.56}),
            ("full", {"Joy": 1.0}),
            ("concern", {"Concern": 1.0}),
            ("rest", {"Rest": 1.0}),
            ("resolve", {"Resolve": 1.0}),
        ]:
            pose.expression(arm, values)
            ctx.view_layer.update()
            shots[key] = measure(parts, deps, rigorous)
            print(
                "SECTION",
                source.parent.name,
                key,
                shots[key]["center_gap_mm"],
                shots[key]["exposed_skin"],
                shots[key].get("invalid", {}),
                flush=True,
            )
    return shots


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("files", type=Path, nargs="+")
    parser.add_argument("--rigorous", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    result = {}
    for file in args.files:
        result[file.parent.name] = check(file, args.rigorous)
        args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    if args.rigorous:
        assert not any(e["invalid"] for shots in result.values() for e in shots.values())


if __name__ == "__main__":
    main()
