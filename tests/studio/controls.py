# SPDX-License-Identifier: GPL-3.0-or-later
"""Produce deliberately large changes on draft heads to test sensitivity. No API requests."""

import argparse
import copy
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from astra_modeler.spec import read
from astra_modeler.studio.records import write


def controls():
    recipe = read(ROOT / "examples/studio/lyra.json")["character"][0]
    row = {k: recipe[k] for k in ("name", "style", "hair", "face")}
    row.update(part="head", quality="draft", art={"softness": 0.6, "shade": 0.43, "face_line": 0.65})
    eyes = copy.deepcopy(row)
    eyes["face"].update(
        eyes=0.82,
        openness=0.74,
        iris=0.84,
        pupil=0.77,
        glint=0.45,
        lash=1.29,
        gaze=[0.65, -0.75],
        brow=-0.92,
    )
    face = copy.deepcopy(row)
    face["face"].update(
        smile=-0.94, jaw=1.11, blush=0.98, mouth_height=-0.04, nose_tint=1.15, nose=1.36, lip=1.18
    )
    finish = copy.deepcopy(row)
    finish["art"].update(softness=0, shade=1, face_line=2.24, hair_line=2.2, shine=0.04)
    for part, source, group, edits in [
        (
            "eyes",
            eyes,
            "face",
            {
                "restored": dict(
                    eyes=1.012,
                    openness=0.994,
                    iris=1.0,
                    pupil=1.0,
                    glint=1.0,
                    lash=1.0,
                    gaze=[-0.0722, -0.0746],
                    brow=0.0,
                ),
                "bright": dict(
                    eyes=1.043,
                    openness=1.075,
                    iris=1.045,
                    pupil=1.115,
                    glint=1.26,
                    lash=0.86,
                    gaze=[-0.09, 0.005],
                    brow=0.12,
                ),
                "wide": dict(
                    eyes=1.10,
                    openness=1.14,
                    iris=0.80,
                    pupil=0.78,
                    glint=0.8,
                    lash=1.23,
                    gaze=[0.0, 0.0],
                    brow=0.88,
                ),
            },
        ),
        (
            "face",
            face,
            "face",
            {
                "restored": dict(
                    smile=0.761,
                    jaw=0.98,
                    blush=0.81,
                    mouth_height=-0.0095,
                    nose_tint=1.0,
                    nose=0.945,
                    lip=1.0053,
                ),
                "calm": dict(
                    smile=0.38,
                    jaw=0.97,
                    blush=0.27,
                    mouth_height=-0.005,
                    nose_tint=0.23,
                    nose=0.94,
                    lip=1.05,
                ),
                "bright": dict(
                    smile=1.0, jaw=0.94, blush=0.47, mouth_height=0.006, nose_tint=0.12, nose=0.83, lip=0.95
                ),
            },
        ),
        (
            "finish",
            finish,
            "art",
            {
                "soft": dict(shade=0.40, softness=0.8, face_line=0.65, hair_line=0.76, shine=1.0),
                "graphic": dict(shade=0.8, softness=0.16, face_line=1.0, hair_line=1.13, shine=1.55),
                "flat": dict(shade=0, softness=0, face_line=0, hair_line=0, shine=0),
            },
        ),
    ]:
        yield (
            part,
            dict(character=[source]),
            dict(candidates=[dict(id=k, patch={group: v}) for k, v in edits.items()]),
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--only", choices=("eyes", "face", "finish"))
    args = parser.parse_args()
    for part, recipe, plan in controls():
        if args.only and part != args.only:
            continue
        path = args.out / part
        path.mkdir(parents=True)
        write(path / "recipe.json", recipe)
        write(path / "plan.json", plan)
        result = subprocess.run(
            [
                sys.executable,
                str(ROOT / "astra_modeler/agent.py"),
                "studio",
                "--recipe",
                str(path / "recipe.json"),
                "--part",
                part,
                "--plan",
                str(path / "plan.json"),
                "--views",
                "front",
                "left",
                "right",
                "full",
                "--size",
                "352",
                "--samples",
                "5",
                "-o",
                str(path / "study"),
            ],
            check=True,
            stdout=subprocess.PIPE,
            text=True,
        )
        print(part, json.loads(result.stdout)["checks"], flush=True)


if __name__ == "__main__":
    main()
