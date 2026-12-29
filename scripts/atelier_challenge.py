# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproduce the separate, post-freeze illustration exercise in a fresh directory.

This is a record of authored decisions for one illustration, not a new preset.
Use Blender 4.3.2 on PATH with --height 1800 for the original cameras.
"""

import argparse
import json
import sys
import tempfile
import zipfile
from copy import deepcopy
from pathlib import Path

from atelier_examples import ALL, INPUTS, invoke
from atelier_masks import check_size, read_mask
from atelier_report import digest, read, worst_eye

# These are the precise bytes sealed before the reference was illustrated.
FROZEN = INPUTS / "challenge" / "frozen"
EXT = FROZEN / "astra_modeler-0.10.0.zip"
SKILL = FROZEN / "astra-modeler-codex-0.10.0.zip"

SOURCE = INPUTS / "challenge"
PICTURE = SOURCE / "Kohaku.png"
LAYOUT = SOURCE / "guide.json"
VIEWS = ("front", "turn", "side", "back", "face", "quarter", "profile", "nape")
TOOLS = (
    (EXT, "dbfb93717434c8f4bc5801a4895ec616234772a82680eb0a1b8412a59431cee7"),
    (SKILL, "db38abfd47b6bd63e58e220ecdc86d7ec048ae3925571c8dd74c00d1a71d682c"),
)
STAGES = ("mass", "layer", "model")


def check_frozen():
    if not __debug__:
        raise ValueError("Enable assertions")
    for path, expected in TOOLS:
        if digest(path) != expected:
            raise ValueError(f"The sealed build differs from the published protocol for {path.name}")


def save(path, data):
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    return path


def read_design():
    # A normal Python example. Keep it independent of both Blender and the fitting code.
    from importlib.util import module_from_spec, spec_from_file_location

    spec = spec_from_file_location("challenge_design", SOURCE / "design.py")
    example = module_from_spec(spec)
    spec.loader.exec_module(example)
    return example.design("tips"), example.finish


def stage_inputs(root, agent):
    marks = root / "marks"
    shape = root / "shape"
    details = root / "unraised"
    design, adjust = read_design()
    primary = restricted(design, "mass")
    invoke(
        *agent,
        "--recipe",
        save(root / "start.json", primary),
        "--plan-hair",
        "--emblem-svg",
        SOURCE / "kite.svg",
        "--mount",
        "chest",
        "--guide",
        LAYOUT,
        "--fit",
        "-o",
        marks,
    )
    invoke(
        *agent,
        "--recipe",
        marks / "recipe.json",
        "--guide",
        LAYOUT,
        "--drawing",
        PICTURE,
        "--fit-outline",
        "--height",
        700,
        "--samples",
        4,
        "--views",
        "front",
        "--require-pass",
        "-o",
        shape,
    )
    fitted = read(shape / "recipe.json")
    for k in ("locks", "lock_style"):
        fitted[k] = design[k]
    fitted = adjust(fitted)
    invoke(*agent, "--recipe", save(root / "styled.json", fitted), "--plan-hair", "-o", details)
    pending = read(details / "handoff.json")["eye_clearance"]
    assert pending["option"]["leader"] == "Hook"
    candidate = read(details / "fringe-option.json")
    for k in fitted:
        if k != "locks":
            assert fitted[k] == candidate[k], k
    assert [k for k in fitted["locks"] if fitted["locks"][k] != candidate["locks"][k]] == ["Hook"]
    return candidate


def restricted(design, step):
    result = deepcopy(design)
    ranks = ("primary", "secondary", "accent")[: STAGES.index(step) + 1]
    for key, style in design["lock_style"].items():
        if style["rank"] not in ranks:
            del result["locks"][key], result["lock_style"][key]
    return result


def study(root, agent, height):
    preferred = stage_inputs(root, agent)
    for name in STAGES:
        recipe = save(root / (name + ".json"), restricted(preferred, name))
        plan = root / ("plan-" + name)
        invoke(*agent, "--recipe", recipe, "--plan-hair", "-o", plan)
        assert read(plan / "recipe.json") == read(recipe)
        stage = root / name
        args = [] if name == "mass" else ["--against", root / "mass"]
        if name == "model":
            args += ["--glb", "--motion"]
        invoke(
            *agent,
            "--recipe",
            plan / "recipe.json",
            "--guide",
            LAYOUT,
            "--drawing",
            PICTURE,
            "--height",
            height,
            "--samples",
            8,
            "--views",
            *(ALL if name == "model" else VIEWS),
            "--require-pass",
            *args,
            "-o",
            stage,
        )
        assert read(plan / "hair.json") == read(stage / "hair.json")
        assert read(stage / "recipe.json") == read(recipe)
    # Isolate the automatic correction after the clump design is complete.
    common = [
        "--height",
        min(1250, height),
        "--samples",
        8,
        "--views",
        "face",
        "quarter",
        "reverse",
        "profile",
        "--require-pass",
    ]
    invoke(*agent, "--recipe", root / "unraised/recipe.json", *common, "-o", root / "before")
    model = root / "model/model.blend"
    invoke(*agent, model, *common, "--against", root / "before", "-o", root / "after")
    for pose, look, angles in (
        ("wave", "Joy=0.86", ["front", "turn", "portrait", "hand"]),
        ("present", "Joy=0.43", ["front", "turn", "other", "portrait"]),
        ("bend", "Blink=1", ["side", "quarter", "knees"]),
    ):
        invoke(
            *agent,
            model,
            "--height",
            height,
            "--samples",
            8,
            "--pose",
            pose,
            "--expression",
            look,
            "--views",
            *angles,
            "--require-pass",
            "-o",
            root / pose,
        )
    invoke(*agent, model, "--no-render", "--require-pass", "-o", root / "reopen")
    assert read(root / "reopen/recipe.json") == preferred
    assert read(root / "reopen/audit.json")["passed"]


def assemble_evidence(folder):
    check_frozen()
    expected = read(folder / "model/recipe.json")
    original = read(folder / "unraised/recipe.json")
    difference = [k for k in expected if expected[k] != original[k]]
    assert difference == ["locks"]
    assert [k for k, v in expected["locks"].items() if original["locks"][k] != v] == ["Hook"]
    refs = read(LAYOUT)
    proofs = {}
    rows = {}
    for stage in STAGES:
        base = folder / stage
        assert read(base / "recipe.json") == restricted(expected, stage)
        plan = read(folder / ("plan-" + stage) / "hair.json")
        assert plan == read(base / "hair.json")
        audit = read(base / "audit.json")
        assert audit["passed"]
        match = read(base / "comparison.json")
        assert match["input_sha256"] == digest(PICTURE)
        cameras = []
        if stage != "mass":
            pairs = read(base / "revision.json")["pairs"]
            assert {v["view"] for v in pairs if v["mode"] == "aligned"} == {
                k + "-aligned" for k in refs["views"]
            }
            cameras = [v["view"] for v in pairs if v["mode"] == "camera"]
            assert "front" in cameras and "side" in cameras
        for view, item in match["views"].items():
            rgb = read_mask((base / (view + "-delta.png")).read_bytes())
            signature = check_size(*rgb, item, refs["views"][view]["crop"])
            assert proofs.setdefault(view, signature) == signature
        rows[stage] = dict(
            plan=plan["plan_id"],
            counts=plan["counts"],
            recipe_sha256=digest(base / "recipe.json"),
            worst_iris=worst_eye(base),
            comparison=match["views"],
            triangles=audit["triangles"],
            bones=audit["rig"]["bones"],
            review=audit["review"],
            matched_cameras=cameras,
            body=audit["body"],
        )
    assert all(entry["body"] == rows["mass"]["body"] for entry in rows.values())
    after = worst_eye(folder / "after")
    assert rows["model"]["worst_iris"] == after
    before = worst_eye(folder / "before")
    assert before["fraction"] > after["fraction"]
    assert read(folder / "before/recipe.json") == original
    assert len(read(folder / "after/revision.json")["pairs"]) == 4
    poses = {}
    for name in ("wave", "bend", "present", "reopen"):
        audit = read(folder / name / "audit.json")
        assert audit["passed"] and not audit["unavailable_poses"]
        assert read(folder / name / "recipe.json") == expected
        poses[name] = dict(review=audit["review"], checks=list(audit["poses"]))
    model = folder / "model"
    exports = read(model / "export.json")
    assert exports["animated"] and not exports["skipped"]
    assert exports["bytes"] == (model / "model.glb").stat().st_size
    hashes = {part: digest(model / part) for part in ("model.glb", "model.blend", "model.html")}
    return dict(
        software={tool.name: checksum for tool, checksum in TOOLS},
        inputs={p.name: digest(p) for p in (SOURCE / "design.py", PICTURE, LAYOUT, SOURCE / "kite.svg")},
        stages=rows,
        change=dict(only="Hook", before=before, after=after),
        reopen=poses,
        game=exports,
        files=hashes,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--height", type=int, default=1800)
    parser.add_argument("--inspect", action="store_true", help="Only recount an existing run")
    args = parser.parse_args()
    root = args.folder.resolve()
    check_frozen()
    if not args.inspect:
        root.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as launch, zipfile.ZipFile(SKILL) as archive:
            archive.extractall(launch)
            agent = [
                sys.executable,
                Path(launch) / "astra-modeler/scripts/astra_modeler/agent.py",
                "atelier",
            ]
            study(root, agent, args.height)
    save(root / "evidence.json", assemble_evidence(root))
    print("COLD DESIGN PASS", root)


if __name__ == "__main__":
    main()
