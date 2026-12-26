# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay the two finite, exploratory fringe sweeps on the shipped Lyra Studio .blend.

Cache face-ray hits and unchanged hair. Transform only the three changed lock deltas
back into head space. This quick screen assumes the sample's other fits leave these
locks alone. Signed nearest-surface samples near the tips are approximate and may
miss intersections. Rebuild the real character and render both finalists in Studio.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import copy
from types import SimpleNamespace

import bpy
import numpy as np

from astra_modeler.character import hair
from astra_modeler.character.geometry import Frame, rotation
from astra_modeler.character.materials import palette
from astra_modeler.character.templates import project
from astra_modeler.projection import Camera, Geometry, World
from astra_modeler.spec import Project, fingerprint, read
from astra_modeler.studio import optics, session, verify
from astra_modeler.studio.records import write

destination = Path(sys.argv[sys.argv.index("--") + 1])
if destination.exists() or destination.is_symlink():
    raise ValueError("Choose a new file")
c = bpy.context
verify.locate(c, "Lyra", None)
row = session.source(c, "Lyra")
if row != read(ROOT / "astra_modeler/demo/studio/lyra.json")["character"][0]:
    raise ValueError("This experiment requires the Lyra Studio sample")
w = World(c, Project(project(row)), paint=False)
spec = row["hair"]
sel = ["Crest", "Parting", "Wispy"]
pre = "Lyra.Hair."
fixed = w.group(k for k in w.names if k.startswith(pre) and k[len(pre) :] not in sel)
face = w.group(k for k in w.names if k.startswith("Lyra.Face."))
center, span, base = optics.axes(row, "front")
scale = row.get("scale", 1)
sample = 512
records = []
labels = []
for yaw, pitch in [(-45, 35), (45, 35), (-45, 45), (45, 45), (-45, 0), (45, 0), (0, 0), (0, 35)]:
    cam = Camera("front", center, sample / span, sample, sample, span * 5)
    x, y, z = (base @ rotation([0, 0, yaw]) @ rotation([-pitch, 0, 0])).T
    cam.axes = np.array([x, z, -y])
    for side in ("L", "R"):
        if yaw and ((yaw < 0) != (side == "L")):
            continue
        iris = "Lyra.Face." + side + ".Eye.Iris"
        x0, y0, x1, y1 = cam.rect(w.surface(iris).points)
        p = np.mgrid[x0:x1, y0:y1].reshape(2, -1).T
        ids, d = cam.rays(face.tree, pixels=p)
        seen = (ids >= 0) & (face.owners(ids) == face.names.index(iris))
        h, r = cam.rays(fixed.tree, pixels=p[seen])
        ok = ~((h >= 0) & (r < d[seen] - span * 1e-6))
        labels.append(dict(yaw=yaw, pitch=pitch, side=side))
        records.append((cam, p[seen][ok], d[seen][ok] - span * 1e-6, seen.sum()))


def generate(locks):
    g = Frame(palette(row), row["quality"]).child("Hair", scale=[spec.get("width", 1), 1, 1])
    g.lock_edits.update(locks)
    hair.fringe(g, spec.get("part", 0), spec.get("bangs", 1), spec.get("sweep", 0), spec["shine"])
    return {name: g.pieces["Hair." + name].points for name in sel}


ref = generate(spec["locks"])
scalp = w.surface("Lyra.Face.Head")


def measure(locks):
    edited = generate(locks)
    objects = []
    for name in sel:
        s = w.surface(pre + name)
        pts = s.points + (edited[name] - ref[name]) @ base.T * scale
        objects.append(SimpleNamespace(name=name, points=pts, tris=s.tris))
    geo = Geometry(objects)
    result = []
    for cam, p, d, n in records:
        h, r = cam.rays(geo.tree, pixels=p)
        result.append(round(float((len(p) - np.sum((h >= 0) & (r < d))) / n), 3))
    gaps = []
    for o in objects:
        low = ((o.points - center) @ base)[:, 2] < 0.10
        pts = o.points[low]
        if len(pts):
            hs = []
            for p in pts[::4]:
                point, normal, _, dist = scalp.tree.find_nearest(p)
                hs.append(np.sign((p - np.asarray(point)) @ np.asarray(normal)) * dist)
            gaps.append(round(float(min(hs)), 4))
        else:
            gaps.append(None)
    return result, gaps


def edit(shift, z, width=1):
    locks = copy.deepcopy(spec["locks"])
    for name in sel:
        values = locks[name]
        x, _, h = values["tip"]
        values["tip"] = [x, shift, round(h + z, 6)]
        values["taper"] = round(values.get("taper", 1) * width, 5)
    return locks


def record(locks):
    visible, gap = measure(locks)
    return dict(locks=locks, visible=visible, gap=gap)


coarse = [record(edit(y, z)) for y in (0, 0.02, 0.04, 0.06, 0.08, 0.10) for z in (0, 0.035, 0.075, 0.11)]
# The follow-up uses asymmetric depths to preserve a gap at the wispy strand.
probes = [
    (0.020, 0.095, 0.80),
    (0.025, 0.095, 0.82),
    (0.025, 0.105, 0.90),
    (0.025, 0.110, 0.85),
    (0.021, 0.120, 0.80),
    (0.025, 0.130, 0.80),
    (0.018, 0.150, 0.80),
    (0.023, 0.170, 0.75),
    (0.026, 0.090, 0.70),
    (0.035, 0.078, 0.72),
]
refined = []
for args in probes:
    locks = edit(*args)
    locks["Wispy"]["tip"][1] = 0.012
    locks["Crest"]["tip"][0] = 0.044
    refined.append(record(locks))
shortlist = read(ROOT / "examples/studio/elevated.json")["candidates"]
for i, candidate in zip((3, 7), shortlist, strict=True):
    if refined[i]["locks"] != candidate["patch"]["hair"]["locks"]:
        raise ValueError("Candidate no longer matches the experiment")
    refined[i]["id"] = candidate["id"]
write(
    destination,
    dict(
        recipe=fingerprint(row), sample=sample, views=labels, gap_order=sel, coarse=coarse, refined=refined
    ),
)
print("FRINGE PROBE PASS", len(coarse), len(refined))
