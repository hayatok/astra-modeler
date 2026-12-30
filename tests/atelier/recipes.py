# SPDX-License-Identifier: GPL-3.0-or-later
"""Rebuild every distributed example with the installed add-on's real operators.

Use Python 3.12, BLENDER=/path/to/blender and trusted local Astra packages.
The outer test runs once. Each recipe starts in a new Blender process.
"""

import hashlib
import json
import sys
import zipfile
from pathlib import Path


def exercise(folder):
    import addon_utils
    import bpy

    def run(operation):
        result = bpy.ops.astra.atelier(action=operation)
        assert result == {"FINISHED"}, operation
        return bpy.context.scene.astra_builder

    def doc(settings, name):
        return json.loads((Path(settings.last) / name).read_text(encoding="utf-8"))

    assert addon_utils.check("bl_ext.user_default.astra_modeler") == (True, True)
    initial = bpy.context.scene
    objects = set(initial.objects)
    controls = initial.astra_builder
    file = folder / "生成条件.json"
    cfg = json.loads(file.read_text(encoding="utf-8"))
    controls.file, controls.folder = str(file), str(folder)
    controls.clip = True
    run("load")
    assert doc(run("save"), "recipe.json") == cfg
    run("guides")
    plan = bpy.context.scene
    assert plan != initial and all(o.type != "MESH" for o in plan.objects)
    count = []
    for rank in ("primary", "secondary", "accent"):
        run(rank)
        count.append(sum(bool(o.get("astra_path")) and not o.hide_get() for o in plan.objects))
    diagram = run("diagram")
    assert doc(diagram, "recipe.json") == cfg
    hair = doc(diagram, "hair.json")
    assert count[0] > 0 and count[0] <= count[1] <= count[2] == len(hair["clumps"])
    run("build")
    scene = bpy.context.scene
    assert scene not in (plan, initial) and set(initial.objects) == objects
    data = json.loads(scene["astra_atelier"])
    assert data["settings"] == cfg and data["hair_plan_id"] == hair["plan_id"]
    audit = doc(run("inspect"), "audit.json")
    assert audit["passed"] and not audit["errors"] and not audit["review"]
    assert not audit["unavailable_poses"] and audit["body"]["components"] == 1
    settings = run("export")
    out = doc(settings, "export.json")
    assert doc(settings, "hair.json") == hair
    for section, filename in (("paint", "paint.svg"), ("emblem", "emblem.svg")):
        assert (Path(settings.last) / filename).is_file() == (section in cfg)
    assert out["animated"] and out["textures"] == 1 and not out["skipped"] and len(out["targets"]) == 7
    assert out["triangles"] == audit["triangles"]
    assert (Path(settings.last) / "model.glb").stat().st_size == out["bytes"]
    assert (Path(settings.last) / "model.html").is_file()
    result = dict(
        blender=bpy.app.version_string,
        clumps=count,
        plan=data["hair_plan_id"],
        triangles=out["triangles"],
        joints=out["joints"],
        poses=list(audit["poses"]),
        paint=len(cfg.get("paint", [])),
    )
    print("RECIPE OK", json.dumps(result, separators=(",", ":")), flush=True)


def check(archive, output):
    from install import isolated

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
    from atelier_kit import hashes_in
    from package import EXT, package

    package(EXT, validate=True)
    report = {
        "addon": hashlib.sha256(EXT.read_bytes()).hexdigest(),
        "archive": hashlib.sha256(archive.read_bytes()).hexdigest(),
        "examples": {},
    }
    with isolated() as (home, call, _), zipfile.ZipFile(archive) as z:
        call("--command", "extension", "install-file", "-r", "user_default", "-e", EXT)
        index = hashes_in(z)
        recipes = sorted(p for p in index if p.endswith("/recipe.json"))
        assert {k.split("/")[0] for k in recipes} == {"Cel", "Ink", "Wash", "Jewel", "Sora", "Mio"}
        for entry in recipes:
            folder = home / f"例 {len(report['examples'])}"
            folder.mkdir()
            (folder / "生成条件.json").write_bytes(z.read(entry))
            result = call(
                "-t", "2", "--python-exit-code", "1", "-P", Path(__file__).resolve(), "--", folder
            )
            (line,) = [s for s in result.splitlines() if s.startswith("RECIPE OK ")]
            row = json.loads(line.removeprefix("RECIPE OK "))
            report["examples"][entry] = dict(recipe=index[entry], **row)
            print(entry, row["blender"], row["clumps"], row["triangles"], flush=True)
    assert len(report["examples"]) == len(recipes) == 6
    with output.open("x", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print("RECIPE INSTALL PASS", archive.name)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    if "--" in sys.argv:
        exercise(Path(sys.argv[sys.argv.index("--") + 1]))
    else:
        check(*map(Path, sys.argv[1:]))
