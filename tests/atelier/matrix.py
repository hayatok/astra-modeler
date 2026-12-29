# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise reproducible designs across the supported control ranges in isolated scenes."""

import json
import random
import sys
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from astra_modeler.atelier import audit, stage
from astra_modeler.atelier.settings import LIMITS, resolve


def scenarios():
    for style in ("tail", "crop", "flow", "bob"):
        for fringe, garment in (("sweep", "pleated"), ("straight", "sport"), ("split", "shorts")):
            yield dict(hair=dict(style=style, fringe=fringe), outfit=dict(style=garment))
    yield dict(
        hair=dict(style="bob", fringe="straight", swing=0.0),
        outfit=dict(style="training"),
        quality="studio",
    )
    yield dict(
        hair=dict(style="tail", swing=-0.94),
        outfit=dict(style="pleated", sash="right", length=1.49),
        quality="studio",
    )
    yield dict(
        hair=dict(style="flow", length=1.4, fringe="split"),
        outfit=dict(style="shorts", sleeve="glove", neck="tie", boot=1.6),
    )
    yield dict(
        body=dict(reach=1.19, stance=1.29, shoulders=1.18, grip=0.83, definition=0.82),
        hair=dict(style="crop", fringe="straight", clips="bar"),
        outfit=dict(style="sport"),
    )
    rng = random.Random(791204)
    for i in range(40):
        cfg = {}
        for group in ("body", "face", "hair", "outfit"):
            cfg[group] = {}
            for k, (center, low, high) in LIMITS[group].items():
                if (
                    (i < 24 and k in ("plaits", "ombre"))
                    or k.endswith("_offset")
                    or k
                    in (
                        "braid_width",
                        "waves",
                        "lid_curve",
                        "brow_level",
                        "brow_arch",
                        "eye_level",
                        "pupil_size",
                        "mouth_width",
                        "mouth_level",
                        "wrinkles",
                        "hem",
                        "lapel",
                        "cheeks",
                    )
                ):
                    continue  # Preserve the original seed series.
                cfg[group][k] = (
                    round(rng.triangular(low, high, 0.0 if k == "grip" else center), 5)
                    if k not in ("folds", "plaits")
                    else rng.randint(low, high)
                )
        cfg["hair"].update(
            style=("tail", "bob", "flow", "crop")[i % 4],
            fringe=("split", "straight", "sweep")[i % 3],
            clips=("bar", "none", "pair")[i % 3],
        )
        cfg["outfit"].update(
            style=("pleated", "pleated", "sport", "shorts", "training")[i % 5],
            sleeve=("glove", "bare")[i % 2],
            neck=("sun", "tie", "plain")[i % 3],
        )
        if i >= 24:
            cfg["hair"]["style"] = "braids"
            cfg["outfit"]["sleeve"] = "puff" if i % 3 != 2 else "bare"
        yield cfg
    yield dict(hair=dict(style="braids", fringe="split"), outfit=dict(sleeve="puff"), quality="studio")
    yield dict(hair=dict(style="braids", length=0.63, plaits=10, volume=1.2), outfit=dict(sleeve="puff"))
    yield dict(hair=dict(style="braids", length=1.48, plaits=4, swing=-1), outfit=dict(sleeve="glove"))
    yield json.loads((ROOT / "examples" / "atelier" / "sora.json").read_text(encoding="utf-8"))

    # The first sixty entries preserve the earlier random sequence.
    for name in ("mei", "nagi", "rei"):
        yield json.loads((ROOT / "examples" / "atelier" / (name + ".json")).read_text(encoding="utf-8"))
    for i in range(9):
        face = {key: rng.choice((lo, hi)) for key, (_, lo, hi) in LIMITS["face"].items()}
        yield dict(
            face=face,
            body={"slope_offset": (-2, 3.25, 8)[i % 3], "grip": rng.choice((0.0, 1.0))},
            hair=dict(
                style=("bob", "tail", "crop", "braids", "flow")[i % 5],
                fringe=("straight", "sweep", "split")[i // 3],
            ),
            outfit=dict(style=("sport", "pleated", "training")[i % 3], wrinkles=1.25 if i < 6 else 0.0),
        )

    # Independently vary the ear and clump direction, including the
    # thinnest hair, high lifts, close crops and longer fitted skirts.
    for i in range(24):
        yield dict(
            hair=dict(
                style=("crop", "braids", "bob", "flow", "tail")[i % 5],
                fringe=("sweep", "split", "straight")[i % 3],
                waves=0.96,
                tuck=("left", "right", "both")[i // 8],
                clips=("bar", "pair")[i % 2],
                part=(-0.82, 0.72)[(i // 2) % 2],
                whorl=(0.49, -0.68)[i % 2],
                volume=(0.82, 1.2)[(i // 3) % 2],
                lift=(0.8, 0.2)[i % 2],
            ),
            outfit=dict(
                style="pleated",
                length=(0.87, 1.45, 1.95)[i % 3],
                flare=(0.93, 1.16)[(i // 4) % 2],
                trim=("uniform", "minimal")[i % 2],
                sash=("none", "right", "left")[(i // 2) % 3],
            ),
        )

    # Exercise the new connected outerwear, closed insignia and clamps in
    # addition to the original 96 designs. Include a curve-only hair draft.
    from astra_modeler.atelier import groom, insignia

    art = ROOT / "examples/atelier"
    yura = resolve(json.loads((art / "yura.json").read_text(encoding="utf-8")))
    yura, _ = groom.apply(yura, art / "yura-locks.svg")
    yura["emblem"] = insignia.read(art / "moon.svg", ("chest", "hair.L", "boot.L", "boot.R"))
    yield yura
    for i in range(15):
        sites = (("chest",), ("boot.L", "boot.R"), ("hair.R",), ("hair.L", "chest"))[i % 4]
        yield dict(
            quality="studio" if i == 8 else "game",
            body=dict(
                shoulders=(0.9, 1, 1.21)[i % 3],
                chest=(1.2, 1.0, 0.92)[i % 3],
                waist=(0.9, 1.12, 1.04)[(i // 4) % 3],
                reach=(0.92, 1.07, 1.27)[(i // 3) % 3],
                bust=(0.45, 1.0, 1.12)[i % 3],
                arms=(1.23, 0.94, 1.0)[(i // 5) % 3],
                depth=(0.90, 1.12)[i % 2],
                torso=(0.9, 1.15)[(i // 3) % 2],
                thighs=(0.89, 1.15)[i % 2],
                calves=(0.84, 1.22)[i % 2],
            ),
            hair=dict(
                style=("crop", "flow", "bob", "braids", "tail")[i % 5],
                waves=(0.67, 1.0)[i % 2],
                fringe=("split", "sweep", "straight")[i % 3],
                tuck=("left", "right")[i % 2],
            ),
            outfit=dict(
                style=("tailored", "tailored", "shorts", "pleated", "tailored")[i % 5],
                sleeve="bolero" if i != 9 else "bare",
                neck="plain",
                shoes="heel",
                boot=(2.88, 1.95, 1.7)[i % 3],
                hem=(0, 0.33, 1)[(i // 4) % 3],
                lapel=i % 2,
                wrinkles=(0, 1.25)[i % 2],
            ),
            emblem=insignia.read(art / "moon.svg", sites, (0.78, 1.06)[i % 2]),
        )


def main(output, begin=0, end=112):
    trials = []
    for i, base in enumerate(list(scenarios())):
        if not int(begin) <= i < int(end):
            continue
        bpy.ops.wm.read_factory_settings(use_empty=True)
        cfg = resolve({**base, "finish": {"occlusion": 0}})
        row = dict(index=i, settings=cfg)
        try:
            scene, info = stage.make(bpy.context, cfg)
            result = audit.inspect(bpy.context)
            row.update(result)
            print("Test", i, base["hair"]["style"], result["errors"], result["review"], flush=True)
        except Exception as e:
            print("Failure", i, str(e), flush=True)
            row.update(passed=False, exception=str(e))
        trials.append(row)
        Path(output).write_text(
            json.dumps(
                dict(blender=bpy.app.version_string, results=trials),
                ensure_ascii=False,
                indent=2,
                allow_nan=False,
            )
            + "\n",
            encoding="utf-8",
        )
    assert all(r["passed"] for r in trials) and trials


if __name__ == "__main__":
    main(*sys.argv[sys.argv.index("--") + 1 :])
