# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the actual sole heights, rotations and moving joints during the new stance."""

import json
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from astra_modeler.atelier import audit, pose


def trial(folder):
    bpy.ops.wm.open_mainfile(
        filepath=str((folder / "model.blend").resolve()), load_ui=False, use_scripts=False
    )
    ctx = bpy.context
    arm, parts = audit.members(ctx.scene)
    info = audit.read_stage(ctx.scene)
    tag = info["name"]

    def foot_height():
        deps = ctx.evaluated_depsgraph_get()
        return {
            k: float(audit.Surface(o, deps).xyz[:, 2].min())
            for k, o in parts.items()
            if k.endswith((".Heel", ".Sole")) and k.startswith("Boot.")
        }

    rows = []
    with audit.surfaces_only(ctx, parts), audit.restore_pose(ctx, arm):
        pose.set_pose(arm, "stand")
        ctx.view_layer.update()
        before = foot_height()
        assert len(before) >= 2 and all("Boot." + s + ".Sole" in before for s in ("L", "R"))
        for t in (0.0, 0.2, 0.4, 0.6, 0.8, 1.0):
            pose.set_pose(arm, "present", t)
            ctx.view_layer.update()
            current = foot_height()
            floor = max(abs(before[k] - a) for k, a in current.items())
            angle = 0
            for k in ("Foot.L", "Foot.R"):
                foot = arm.pose.bones[k]
                diff = foot.matrix @ foot.bone.matrix_local.inverted()
                angle = max(angle, float(np.linalg.norm(np.array(diff.to_3x3())[2] - [0, 0, 1])))
            assert angle < 0.00005 and floor < 0.00002, (t, angle, floor)
            if t == 0.0:
                assert all(np.allclose(b.matrix_basis, np.eye(4), atol=1e-5) for b in arm.pose.bones)
            if t == 1.0:
                assert arm.pose.bones["Hips"].head.x < -0.025
                assert arm.pose.bones["Hand.R"].head.z > arm.pose.bones["Hand.L"].head.z + 0.10
                assert arm.pose.bones["Little.02.R"].rotation_quaternion.angle > 0.06
            surface = audit.check_pose(ctx, parts, locks=info["locks"], all_pieces=True)
            data = dict(
                amount=t,
                drift_mm=round(floor * 1000, 6),
                level_error=round(angle, 8),
                self=surface["self_intersections"],
                zero=surface["degenerate_triangles"],
                edges=surface["free_edge_contacts"],
                pins=surface["separated"],
                joints=surface["section_area_ratio"],
            )
            rows.append(data)
            print(
                tag,
                t,
                data["drift_mm"],
                list(data["self"]),
                list(data["zero"]),
                [p["parts"] for p in data["edges"]],
                data["pins"],
                flush=True,
            )
    return dict(name=tag, before_m=before, results=rows)


if __name__ == "__main__":
    out, *folders = map(Path, sys.argv[sys.argv.index("--") + 1 :])
    studies = []
    for source in folders:
        studies.append(trial(source))
        out.write_text(
            json.dumps(dict(blender=bpy.app.version_string, studies=studies), indent=2) + "\n",
            encoding="utf8",
        )
    for study in studies:
        for r in study["results"]:
            assert not (r["self"] or r["zero"] or r["edges"] or r["pins"]), (study["name"], r)
            assert (
                len(r["joints"]) == 4
                and min(r["joints"].values()) >= 0.80
                and max(r["joints"].values()) <= 1.25
            )
