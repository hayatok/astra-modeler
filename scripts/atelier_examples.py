# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproduce a character study with the packaged agent and an optional 0.9 baseline.

Use an empty output directory. All calls use local trusted files. The packaged skill
does not contain the examples. Run this from a source checkout with Blender on PATH.
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from package import ROOT, SKILL, VERSION, package

INPUTS = ROOT / "examples/atelier"
NAMES = ("Nagi", "Rei", "Sora", "Mei", "Yura")
ALL = (
    "front",
    "turn",
    "other",
    "side",
    "back",
    "face",
    "portrait",
    "quarter",
    "reverse",
    "profile",
    "opposite",
    "high",
    "crown",
    "nape",
    "low",
    "chest",
    "knees",
    "boot",
    "hand",
)
SHOT = ("front", "turn", "portrait", "side", "back")


def invoke(*args):
    print(">", *args, flush=True)
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("OPENAI_")}
    env.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
    subprocess.run(list(map(str, args)), env=env, check=True)


def portraits(new, name, folder, model, marks, image):
    """Change the facial controls separately, reusing the fitted 3D body and camera."""
    plan = folder / "portrait-plan"
    invoke(
        *new,
        "--recipe",
        model / "recipe.json",
        "--plan-hair",
        "--guide",
        INPUTS / (name.lower() + "-portrait.json"),
        "--fit",
        "-o",
        plan,
    )
    detail = json.loads((plan / "guide.json").read_text(encoding="utf-8"))["portrait"]
    assert detail["camera"] and isinstance(detail["gaze"], (float, int))
    before = folder / "portrait-before"
    after = folder / "portrait-after"
    for path in (before, after):
        recipe = json.loads(marks.read_text(encoding="utf-8"))
        recipe["portrait"] = {**detail, "gaze": 0.0} if path == before else detail
        layout = folder / (path.name + ".json")
        layout.write_text(json.dumps(recipe, indent=2) + "\n", encoding="utf-8")
        subject = (
            [model / "model.blend"]
            if path == before
            else ["--recipe", plan / "recipe.json", "--against", before]
        )
        invoke(
            *new,
            *subject,
            "--guide",
            layout,
            "--drawing",
            image,
            "--height",
            800,
            "--samples",
            8,
            "--views",
            "front",
            "portrait",
            "quarter",
            "profile",
            "--require-pass",
            "-o",
            path,
        )
    change = json.loads((after / "revision.json").read_text(encoding="utf-8"))
    assert len(change["pairs"]) == 8
    assert any(p["mode"] == "portrait" for p in change["pairs"])
    a, b = (json.loads((f / "recipe.json").read_text(encoding="utf-8")) for f in (before, after))
    assert a.pop("face") != b.pop("face") and a == b


def fringe_trial(new, folder, height):
    """Check the proposed fringe in isolation before adjusting the silhouette."""
    invoke(
        *new,
        "--recipe",
        folder / "plan/recipe.json",
        "--against",
        folder / "fringe-before",
        "--views",
        "face",
        "reverse",
        "quarter",
        "opposite",
        "profile",
        "--height",
        min(height, 1300),
        "--samples",
        8,
        "--require-pass",
        "-o",
        folder / "fringe-after",
    )


def study(name, folder, scripts, opts):
    new = [sys.executable, scripts / "astra-modeler/scripts/astra_modeler/agent.py", "atelier"]
    recipe = INPUTS / (name.lower() + ".json")
    plan = folder / "plan"
    args = ["--recipe", recipe]
    vectors = []
    if name == "Yura":
        vectors = [
            "--hair-svg",
            INPUTS / "yura-locks.svg",
            "--emblem-svg",
            INPUTS / "moon.svg",
            "--mount",
            "chest",
            "hair.L",
            "boot.L",
            "boot.R",
        ]
    guide = []
    setup = []
    if name != "Mei":
        marks = INPUTS / (name.lower() + "-guide.json")
        image = INPUTS / (name + ".png")
        guide = ["--guide", marks, "--drawing", image]
        setup = ["--guide", marks, "--fit"]
    folder.mkdir()
    start = folder / "hair-start" if name == "Yura" else plan
    invoke(*new, "--plan-hair", *args, *vectors, *setup, "-o", start)
    control_recipe = recipe
    if name == "Yura":
        # Audition the specific variation chosen for this character. Do
        # not automatically accept every clearance proposal on new art.
        option = start / "fringe-option.json"
        invoke(*new, "--plan-hair", "--recipe", option, "-o", plan)
        assert (
            json.loads((plan / "hair.json").read_text())["plan_id"]
            == json.loads((start / "handoff.json").read_text())["eye_clearance"]["option"]["plan_id"]
        )
        # Keep the same drawing of the hair for all body ablations.
        control_recipe = folder / "unfitted.json"
        ctrl = json.loads(option.read_text())
        ctrl["body"] = json.loads(recipe.read_text())["body"]
        control_recipe.write_text(json.dumps(ctrl, indent=2) + "\n", encoding="utf8")
    shots = SHOT if opts.quick else ALL
    capture = ["--height", opts.height, "--samples", 8]
    model = folder / "model"
    invoke(
        *new,
        "--recipe",
        plan / "recipe.json",
        *guide,
        *(["--fit-outline"] if guide else []),
        *capture,
        "--views",
        *shots,
        "--glb",
        "--motion",
        "--require-pass",
        "-o",
        model,
    )
    # These two files include independently rebuilt guide data. A mismatch
    # here means the model did not use the planned clumps.
    for path in ("recipe.json", "hair.json"):
        before, after = (json.loads((base / path).read_text(encoding="utf-8")) for base in (plan, model))
        if guide and path == "recipe.json":
            fit = json.loads((model / "outline.json").read_text(encoding="utf-8"))
            assert "back" not in fit["before"]["outline"]
            before["body"].update(fit["adjustments"])
        if before != after:
            raise ValueError("Guide did not survive the round trip: " + path)
    if opts.no_review:
        return
    if name == "Yura":
        invoke(
            *new,
            "--recipe",
            start / "recipe.json",
            "--views",
            "face",
            "reverse",
            "quarter",
            "opposite",
            "profile",
            "--height",
            min(opts.height, 1300),
            "--samples",
            8,
            "--require-pass",
            "-o",
            folder / "fringe-before",
        )
        fringe_trial(new, folder, opts.height)
        invoke(
            *new,
            "--recipe",
            INPUTS / "yura-start.json",
            *guide,
            "--fit",
            "--fit-outline",
            *capture,
            "--views",
            *SHOT,
            "--require-pass",
            "-o",
            folder / "initial",
        )
    if guide:
        for run, settings in (("unfitted", control_recipe), ("marks", plan / "recipe.json")):
            dest = folder / run
            invoke(
                *new,
                "--recipe",
                settings,
                *guide,
                "--height",
                640,
                "--samples",
                8,
                "--views",
                "front",
                "--require-pass",
                "-o",
                dest,
            )
            design = json.loads((model / "hair.json").read_text(encoding="utf-8"))
            control = json.loads((dest / "hair.json").read_text(encoding="utf-8"))
            if design != control:
                raise ValueError("Hair changed between ablations: " + run)
    invoke(
        *new,
        model / "model.blend",
        *capture,
        "--pose",
        "wave",
        "--expression",
        "Joy=0.86",
        "--views",
        "front",
        "turn",
        "portrait",
        "--require-pass",
        "-o",
        folder / "wave",
    )
    invoke(
        *new,
        model / "model.blend",
        "--height",
        min(1200, opts.height),
        "--samples",
        6,
        "--pose",
        "bend",
        "--expression",
        "Blink=1",
        "--expression",
        "Look.L=1",
        "--views",
        "side",
        "quarter",
        "knees",
        "--require-pass",
        "-o",
        folder / "bend",
    )
    invoke(
        *new,
        model / "model.blend",
        *capture,
        "--pose",
        "present",
        "--expression",
        "Joy=0.36",
        "--views",
        "front",
        "turn",
        "other",
        "portrait",
        "--require-pass",
        "-o",
        folder / "present",
    )
    if guide and not opts.quick:
        portraits(new, name, folder, model, marks, image)
    if opts.baseline and guide:
        legacy(name, folder, scripts, opts)


def legacy(name, folder, scripts, opts):
    image = INPUTS / (name + ".png")
    marks = INPUTS / (name.lower() + "-guide.json")
    capture = ["--height", opts.height, "--samples", 8]
    build_previous(name, folder, scripts, image, marks, capture)
    render_previous(folder, opts.height)


def build_previous(name, folder, scripts, image, marks, capture):
    old = [sys.executable, scripts / "legacy/agent.py"]
    input_file = folder / "source.blend"
    finished = folder / "legacy.blend"
    invoke(
        *old,
        "build",
        "--recipe",
        INPUTS / (name.lower() + "-v09.json"),
        "--save",
        input_file,
        "-o",
        folder / "built",
    )
    invoke(
        *old,
        "finish",
        input_file,
        "--name",
        name,
        "--rig",
        "--style",
        "cel",
        *capture,
        "--shots",
        *SHOT,
        "--save",
        finished,
        "-o",
        folder / "classic",
    )
    invoke(
        os.environ.get("BLENDER", "blender"),
        "-b",
        "--factory-startup",
        "--disable-autoexec",
        finished,
        "--python-exit-code",
        1,
        "-P",
        ROOT / "tests/atelier/legacy.py",
        "--",
        image,
        marks,
        folder / "legacy",
    )


def render_previous(folder, height):
    model = folder / "model"
    finished = folder / "legacy.blend"
    invoke(
        os.environ.get("BLENDER", "blender"),
        "-b",
        "--factory-startup",
        "--disable-autoexec",
        finished,
        "--python-exit-code",
        1,
        "-P",
        ROOT / "tests/atelier/studio_views.py",
        "--",
        model / "recipe.json",
        folder / "matched",
        height,
        *SHOT,
        "quarter",
        "profile",
        "face",
        "knees",
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    p.add_argument("--characters", nargs="+", choices=NAMES, default=NAMES)
    p.add_argument("--height", type=int, default=1800)
    p.add_argument("--quick", action="store_true", help="Use the five presentation views only")
    p.add_argument("--baseline", action="store_true", help="Build the actual 0.9 rigs as well")
    p.add_argument(
        "--no-review",
        action="store_true",
        help="Stop at the saved models, without ablations or other poses",
    )
    opts = p.parse_args()
    if not 192 <= opts.height <= 4096 or len(set(opts.characters)) != len(opts.characters):
        p.error("Give unique names and a height between 192 and 4096.")
    if opts.baseline and opts.no_review:
        p.error("Remove --no-review to run the baseline.")
    package(SKILL, validate=True)
    out = opts.output.resolve()
    out.mkdir()
    with tempfile.TemporaryDirectory() as name:
        scripts = Path(name)
        with zipfile.ZipFile(SKILL) as z:
            z.extractall(scripts)
        if opts.baseline:
            base = ROOT / "dist/astra_modeler-0.9.0.zip"
            archived = json.loads((ROOT / "results/v9/validation.json").read_text(encoding="utf-8"))
            if hashlib.sha256(base.read_bytes()).hexdigest() != archived["assets_sha256"][base.name]:
                raise ValueError("Archived baseline changed")
            with zipfile.ZipFile(base) as z:
                z.extractall(scripts / "legacy")
        (out / "study.json").write_text(
            json.dumps(
                dict(
                    version=VERSION,
                    skill=hashlib.sha256(SKILL.read_bytes()).hexdigest(),
                    samples=8,
                    height=opts.height,
                    characters=opts.characters,
                    baseline=opts.baseline,
                    quick=opts.quick,
                ),
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        for name in opts.characters:
            study(name, out / name, scripts, opts)


if __name__ == "__main__":
    main()
