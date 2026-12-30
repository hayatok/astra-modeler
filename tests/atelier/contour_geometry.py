# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the individual swept volumes at both tessellation levels in Blender."""

import json
import sys
from pathlib import Path

import bpy
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from astra_modeler.atelier.hair import Layout
from astra_modeler.atelier.settings import resolve
from astra_modeler.atelier.sight import rings
from astra_modeler.forms import _join_rings
from astra_modeler.spec import read


def inspect(grid):
    points, faces = _join_rings(grid, False, True)
    mesh = bpy.data.meshes.new("Check")
    try:
        mesh.from_pydata(points.tolist(), [], faces)
        mesh.calc_loop_triangles()
        triangles = [tuple(f.vertices) for f in mesh.loop_triangles]
        tree = BVHTree.FromPolygons(points.tolist(), triangles, all_triangles=True)
        hits = sum(1 for a, b in tree.overlap(tree) if a < b and set(triangles[a]).isdisjoint(triangles[b]))
        return hits, len(triangles)
    finally:
        bpy.data.meshes.remove(mesh)


def run(folder, output):
    data = dict(
        blender=bpy.app.version_string,
        method="Individual swept clumps in head space. Intersect Blender triangles with no shared vertex. Overlap between separate locks is intentional.",
        subjects={},
    )
    for name in ("Cel", "Wash", "Jewel", "Ink", "Sora", "Mio"):
        draft = read(folder / name / "recipe.json")
        scores = data["subjects"][name] = {}
        for quality in ("game", "studio"):
            layout = Layout(resolve({**draft, "quality": quality}))
            hits = {}
            count = 0
            for k, rec in layout.records.items():
                for grid in rings(layout, k, rec):
                    pairs, n = inspect(grid)
                    if pairs:
                        hits[k] = pairs
                    count += n
            scores[quality] = dict(
                locks=len(layout.records),
                triangles=count,
                plan=layout.description()["plan_id"],
                overlap=hits,
            )
            print(name, quality, count, hits, flush=True)
    output.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    assert not any(s["overlap"] for n in data["subjects"].values() for s in n.values())


def turns(output):
    """Exercise the short turn behind the part for thick locks on narrow heads."""
    settings = dict(fringe="straight", hairline=100, density=1, feather=1, tuck="both")
    rows = []
    for width, volume in ((0.90, 1.20), (0.90, 1.05), (0.95, 1.20), (1.00, 1.20), (1.09, 1.20)):
        for part in (-1, -0.8, 0, 0.8, 1):
            for whorl in (0, -part if part else 0.8):
                for style in ("crop", "bob"):
                    hair = dict(style=style, part=part, whorl=whorl, volume=volume, **settings)
                    row = dict(width=width, volume=volume, style=style, part=part, whorl=whorl)
                    for quality in ("game", "studio"):
                        cfg = resolve(dict(quality=quality, face=dict(width=width), hair=hair))
                        design = Layout(cfg)
                        hits = {}
                        for side in ("R", "L"):
                            for i in range(4):
                                key = f"{side}Bridge{i}"
                                grid = next(rings(design, key, design.records[key]))
                                n, _ = inspect(grid)
                                if n:
                                    hits[key] = n
                        row[quality] = hits
                    rows.append(row)
    data = dict(blender=bpy.app.version_string, fixed=settings, sections_per_quality=8, cases=rows)
    output.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    assert len(rows) == 100 and not any(r[q] for r in rows for q in ("game", "studio"))
    print("Temple turns passed", len(rows), "settings at two resolutions", flush=True)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1 :]
    if len(args) == 2 and args[0] == "--turns":
        turns(Path(args[1]))
    else:
        run(*map(Path, args))
