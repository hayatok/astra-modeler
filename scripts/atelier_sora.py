# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay the follow-up art direction separately from the original Sora study.

Uses the actual packaged Codex skill. Do not replace the study result with this
post-hoc experiment. The new design was informed by all views, including back.
"""

import argparse
import json
import runpy
import sys
import tempfile
import zipfile
from pathlib import Path

from atelier_examples import INPUTS, invoke
from atelier_report import ORDER, data, digest, measurements, read, renders, verify_renderer, worst_eye
from package import SKILL, package

ART = INPUTS / "sora"
GUIDE = INPUTS / "sora-portrait.json"
IMAGE = INPUTS / "Sora.png"
STEP = "finish"
SHOTS = (
    "front",
    "turn",
    "side",
    "back",
    "portrait",
    "quarter",
    "face",
    "profile",
    "reverse",
    "nape",
    "knees",
)
POSES = {
    "present": ("Joy=0.36", "front", "turn", "portrait"),
    "wave": ("Joy=0.86", "turn", "portrait"),
    "bend": ("Blink=1", "side", "quarter", "knees"),
}


def save(path, payload):
    with path.open("x", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
        f.write("\n")


def follow_up(study, agent):
    source = study / "model"
    verify_renderer(SKILL, read(study.parent / "study.json")["skill"])
    art = runpy.run_path(str(ART / "design.py"))
    middle = study / "braid-test"
    start = study / "braid-input.json"
    design = art["alter"](data(source, "recipe"), data(source, "hair"))
    save(start, art["refine"](design))
    invoke(*agent, "--recipe", start, "--plan-hair", "-o", middle)
    fine = study / "expression-test"
    invoke(*agent, "--recipe", middle / "recipe.json", "--guide", GUIDE, "--fit", "--plan-hair", "-o", fine)
    layout = data(source, "guide")
    layout["portrait"] = data(fine, "guide")["portrait"]
    guide = study / "finish-guide.json"
    save(guide, layout)
    second = art["loose_ends"](data(middle, "recipe"), data(middle, "hair"))
    proposal = study / "finish-input.json"
    save(proposal, art["expression"](second, data(fine, "recipe")))
    plan = study / "finish-plan"
    invoke(*agent, "--recipe", proposal, "--plan-hair", "-o", plan)
    model = study / STEP
    settings = ("--height", 1800, "--samples", 8, "--require-pass")
    invoke(
        *agent,
        "--recipe",
        plan / "recipe.json",
        "--guide",
        guide,
        "--drawing",
        IMAGE,
        "--against",
        source,
        *settings,
        "--views",
        *SHOTS,
        "--glb",
        "--motion",
        "-o",
        model,
    )
    with tempfile.TemporaryDirectory() as directory:
        check = Path(directory) / "plan"
        invoke(*agent, plan / "hair.blend", "--plan-hair", "-o", check)
        for file in ("hair", "recipe"):
            assert data(check, file) == data(plan, file) == data(model, file)
    for pose, (expression, *views) in POSES.items():
        invoke(
            *agent,
            model / "model.blend",
            "--pose",
            pose,
            "--expression",
            expression,
            *(("--expression", "Look.L=1") if pose == "bend" else ()),
            *(("--height", 1200, "--samples", 6, "--require-pass") if pose == "bend" else settings),
            "--views",
            *views,
            "-o",
            study / f"{STEP}-{pose}",
        )


def proof(study):
    src, dst = study / "model", study / STEP
    checks = {}
    for loc, views in [(STEP, SHOTS)] + [(f"{STEP}-{k}", v[1:]) for k, v in POSES.items()]:
        audit = data(study / loc, "audit")
        assert audit["passed"] and not audit["errors"]
        assert set(renders(study / loc)) == set(views)
        prior = src if loc == STEP else study / loc.removeprefix(STEP + "-")
        earlier = renders(prior)
        aligned = [
            v
            for v, shot in renders(study / loc).items()
            if earlier[v]["projection_id"] == shot["projection_id"]
        ]
        checks[loc] = dict(review=audit["review"], views=list(views), matched_camera=aligned)
    base = data(src, "comparison")
    assert digest(IMAGE) == base["input_sha256"]
    for kind in ("hair", "recipe"):
        assert data(dst, kind) == data(study / "finish-plan", kind)
    compare = data(dst, "revision")
    assert set(row["view"] for row in compare["pairs"] if row["mode"] == "aligned") == {
        k + "-aligned" for k in ORDER
    }
    after = measurements(dst, base)
    for pair in compare["pairs"]:
        k = pair["view"]
        if pair["mode"] == "aligned":
            v = k.removesuffix("-aligned")
            assert pair["before_iou"] == base["views"][v]["iou"]
            assert pair["after_iou"] == after[v]["iou"]
        assert digest(dst / pair["before"]) == digest(src / pair["after"])
    return dict(
        scope="Post-hoc redesign. All views seen. Excluded from study.json.",
        skill=digest(SKILL),
        image=digest(IMAGE),
        input_recipe=digest(src / "recipe.json"),
        source=digest(ART / "design.py"),
        design_id=data(dst, "hair")["plan_id"],
        clumps=data(dst, "hair")["counts"],
        worst_eye=worst_eye(dst),
        checks=checks,
        hashes={
            k: digest(dst / k)
            for k in ("recipe.json", "model.blend", "model.glb", "model.html", "guide.json", "hair.json")
        },
        comparison=compare,
        shape=after,
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Do not disable assertions")
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("character", type=Path, help="The Sora directory in the completed comparison")
    args.add_argument("--inspect", action="store_true", help="Only refresh the supporting measurements")
    command = args.parse_args()
    root = command.character.resolve()
    package(SKILL, validate=True)
    if not command.inspect:
        with tempfile.TemporaryDirectory() as d:
            with zipfile.ZipFile(SKILL) as delivery:
                delivery.extractall(d)
            follow_up(
                root, [sys.executable, Path(d) / "astra-modeler/scripts/astra_modeler/agent.py", "atelier"]
            )
    result = proof(root)
    report = root / "revision-proof.json"
    if report.exists() and command.inspect:
        if read(report) != result:
            raise ValueError(
                "Old measurements differ from the inputs. Retain them separately before recounting."
            )
    else:
        save(report, result)
    print("SORA REVISION PASS", result["clumps"], result["checks"])
