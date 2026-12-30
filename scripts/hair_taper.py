# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare the exact same straight-fringe recipe in two published hair plans."""

import json
import statistics
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace

import bpy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def get(folder, name):
    if folder.is_dir():
        return json.loads((folder / "Mio" / name).read_text(encoding="utf-8"))
    with zipfile.ZipFile(folder) as z:
        return json.loads(z.read("Mio/" + name))


def measure(folder):
    from astra_modeler.atelier.hairfit import fringe_taper

    plan = get(folder, "hair.json")
    settings = get(folder, "recipe.json")
    assert settings["quality"] == "game" and plan["settings"] == settings["hair"]
    layout = SimpleNamespace(
        cfg=plan["settings"], cut=True, records=plan["clumps"], studio=False, braids={}
    )
    data = fringe_taper(layout)
    assert {item["lock"] for item in data["locks"]} == {f"Veil{i}" for i in range(11)}
    losses = [item["drop"] for item in data["locks"]]
    return dict(plan=plan["plan_id"], median=statistics.median(losses), worst=max(losses), **data)


def run(before, after, target):
    assert get(before, "recipe.json") == get(after, "recipe.json")
    data = dict(blender=bpy.app.version_string, baseline=measure(before), current=measure(after))
    for key in ("baseline", "current"):
        row = data[key]
        print(key, row["median"], row["worst"], row["review"], flush=True)
    target.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    run(*map(Path, sys.argv[sys.argv.index("--") + 1 :]))
