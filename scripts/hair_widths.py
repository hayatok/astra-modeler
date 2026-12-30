# SPDX-License-Identifier: GPL-3.0-or-later
"""Measure the isolated effect of the bilateral widths on the swept guides, in Blender."""

import hashlib
import json
import statistics
import sys
import zipfile
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def assess(cfg, widths):
    from astra_modeler.atelier.hair import Layout
    from astra_modeler.atelier.hairfit import residuals
    from astra_modeler.atelier.settings import resolve

    # Evaluate at the same target rows after the curves are already built.
    # An unmeasured design never sees those targets during construction.
    design = Layout(resolve(cfg))
    assert design.cut
    plan = design.description()["plan_id"]
    design.outline = widths
    data = residuals(design)
    return dict(plan=plan, rows=data["samples"])


def run(archive, output):
    result = dict(
        blender=bpy.app.version_string,
        archive=hashlib.sha256(archive.read_bytes()).hexdigest(),
        method="Hold all final settings fixed. Build without and with hair_outline. Measure swept guides at the same head-space rows, equally by side, then average per drawing. No line art, scalp, ears or clips.",
        subjects={},
    )
    with zipfile.ZipFile(archive) as z:
        for name in ("Cel", "Wash", "Jewel", "Ink", "Sora", "Mio"):
            recipe = json.loads(z.read(name + "/recipe.json"))
            values = recipe.pop("hair_outline")
            free = assess(recipe, values)
            guided = assess({**recipe, "hair_outline": values}, values)
            assert guided["rows"] == json.loads(z.read(name + "/distance.json"))["samples"]
            assert free["plan"] != guided["plan"]
            for entry in (free, guided):
                assert all(row["delta"] is not None for row in entry["rows"])
                entry["mae"] = round(statistics.fmean(abs(row["delta"]) for row in entry["rows"]), 4)
            result["subjects"][name] = dict(free=free, guided=guided)
            print(name, free["mae"], guided["mae"], flush=True)
    result["means"] = {
        variant: round(statistics.fmean(x[variant]["mae"] for x in result["subjects"].values()), 4)
        for variant in ("free", "guided")
    }
    print("Width-only means", result["means"])
    with output.open("x", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False, allow_nan=False)
        f.write("\n")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    run(*map(Path, sys.argv[sys.argv.index("--") + 1 :]))
