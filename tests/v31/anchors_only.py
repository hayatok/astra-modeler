# SPDX-License-Identifier: GPL-3.0-or-later
"""Control condition for the Lyra drawing. Only the sparse original edges, no generated images."""

import os
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, os.environ.get("ASTRA_TEST_ROOT", str(ROOT)))
from astra_modeler.character import templates
from astra_modeler.character.construct import layout
from astra_modeler.observe import dump, fresh
from astra_modeler.spec import Project, digest, read
from astra_modeler.surface import anchors, field, portrait, sections


def solve(row, p, guide):
    rule = guide["face"]
    sk = guide["sections"][0]
    x, z, _ = field.grid(rule["resolution"])
    face = portrait._sculpt(row["face"])
    rx = face.dims(z)[0]
    c = np.sqrt(np.maximum(0, 1 - (x / np.maximum(rx, 1e-4)) ** 2))
    prior = -face.surface(x, z)
    delta, info = anchors.profile(p, rule["anchors"], "face", x, z, prior, c)
    delta *= np.clip((z + 0.43) / 0.045, 0, 1) * np.clip((0.616 - z) / 0.055, 0, 1)
    row["face"]["normal_fit"] = field.encode(
        delta[:, x.shape[1] // 2 :], rule["resolution"], digest(p.asset(p.refs[1])), rule["amount"]
    )
    # Choose the same end rows, from the guide only, with no access to silhouettes.
    c = sk["front"]
    first, last = [
        (c["baseline"] - int(c["baseline"] - z * c["vertical_scale"]) - 0.5) / c["vertical_scale"]
        for z in sk["span"]
    ]
    frame = layout(row)
    z = np.linspace(first, last, sk["count"])
    current = sections.cross_section(frame, sk["fit"]["target"], z)
    path, report = anchors.garment(p, sk["anchors"], "skirt", current)
    profile, metrics = sections.fit(frame, sk["fit"], path)
    row["profiles"] = [dict(scan_id="skirt", **profile)]
    return dict(face=info, skirt=report, fit=metrics)


if __name__ == "__main__":
    output = Path(sys.argv[-1])
    project = Project.load(ROOT / "examples/v3/project.json")
    row = templates.recipe("Lyra")
    with fresh(output) as folder:
        report = solve(row, project, read(ROOT / "examples/v31/anchored.json"))
        dump(folder / "report.json", report)
        dump(folder / "recipe.json", dict(character=[row]))
        dump(folder / "project.json", templates.project(row))
    print("CONTROL RECIPE", output, flush=True)
