# SPDX-License-Identifier: GPL-3.0-or-later
"""A matched-camera comparison and an offline blind packet from the actual Blender images."""

import argparse
import json
import shutil
import statistics
import sys
import zipfile
from pathlib import Path

from package import DIST, ROOT, VERSION
from portrait_report import archive, digest, marks_error, read

sys.path.insert(0, str(ROOT))
from astra_modeler.atelier.ballot import RUBRIC, blank, order
from astra_modeler.spec import fingerprint

ART = ROOT / "examples/styles"
EVIDENCE = ROOT / "results/v12"
DOC = ROOT / "docs/v12"
SUBJECTS = ("Cel", "Wash", "Jewel", "Ink", "Sora", "Mio")
HOLD = SUBJECTS[-2:]
VARIANTS = ("v11", "style-only", "v12")
FRAMES = ("front", "turn", "blink", "joy", "side")
LABELS = dict(
    Cel="ナオ・セル画",
    Wash="ナオ・水彩",
    Jewel="ナオ・ゲーム調",
    Ink="レイ・白黒漫画",
    Sora="ソラ",
    Mio="ミオ",
)


def dump(path, data):
    path.write_text(
        json.dumps(data, indent=2, allow_nan=False, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def mapping(row):
    return dict(
        zip(
            "AB",
            (
                "v11" if x == "before" else "v12"
                for x in order(
                    row["v11"]["capture"]["frames"]["front"]["sha256"],
                    row["v12"]["capture"]["frames"]["front"]["sha256"],
                )
            ),
        )
    )


def blind(root):
    """Copy images first. Run the metrics separately after saving observations."""
    for n in SUBJECTS:
        out = root / "blind" / n
        out.mkdir(exist_ok=True, parents=True)
        row = {k: dict(capture=read(root / k / n / "capture.json")) for k in ("v11", "v12")}
        files = {"reference.png": ART / (n + ".png")}
        for label, variant in mapping(row).items():
            for side in ("front", "turn"):
                files[label + "-" + side + ".png"] = root / variant / n / (side + ".png")
        hashes = {name: digest(path) for name, path in files.items()}
        for name, path in files.items():
            shutil.copyfile(path, out / name)
        code = fingerprint(hashes)
        dump(out / "request.json", dict(review_id=code, images=hashes, criteria=RUBRIC))
        dump(out / "ballot.json", blank(code, "AB"))


def means(study, names=SUBJECTS):
    def mean(values):
        return round(statistics.mean(values), 6)

    result = {}
    for phase in VARIANTS:
        rows = [study["subjects"][n]["variants"][phase] for n in names]
        row = dict(
            holdout_px=mean(r["error_px"]["pupils"] for r in rows),
            common_px=mean(r["error_px"]["common"] for r in rows),
        )
        for size in ("12", "30"):
            for area in ("face", "head"):
                row[area + size] = mean(r["diagnostics"]["thumbnail_error"][size][area] for r in rows)
        for view in ("front", "turn"):
            if view == "turn" and phase == "style-only":
                continue
            for region in ("head", "inner"):
                row[view + "_" + region] = mean(r["features"][view][region] for r in rows)
        result[phase] = row
    return result


def results(root, model, output):
    import numpy as np
    from PIL import Image
    from style_features import evaluate

    from astra_modeler.atelier.impression import Study

    output.mkdir(exist_ok=False, parents=True)
    phases = [root / k for k in VARIANTS]
    front = evaluate(model, phases, SUBJECTS, ["front"])
    turn = evaluate(model, [root / "v11", root / "v12"], SUBJECTS, ["turn"])
    meta = {k: v for k, v in front.items() if k != "samples"}
    study = dict(
        version=VERSION,
        baseline="0.11.0",
        baseline_sha256=digest(DIST / "astra_modeler-0.11.0.zip"),
        feature_model=meta,
        subjects={},
    )
    with zipfile.ZipFile(output / "frames.zip", "w") as z:
        for name in SUBJECTS:
            files = [ART / (name + s) for s in (".json", "-guide.json", ".png")]
            cell = read(files[1])["portrait"]
            inputs = {p.name: digest(p) for p in files}
            _, _, w, h = cell["crop"]
            anchor = Study(cell)
            with Image.open(files[-1]) as im:
                original = np.asarray(im.convert("RGB"))[:h, :w]
            variants = {}
            for key in VARIANTS:
                folder = root / key / name
                fit = read(folder / "fit.json")["portrait"]
                cap = read(folder / "capture.json")
                assert cap["seed"] == inputs[files[0].name] and cap["guide"] == inputs[files[1].name]
                assert fit["holdout"] == cell["check"]
                recipe = read(folder / "recipe.json")
                assert all(
                    recipe[k] == v
                    for k, v in read(root / "v11" / name / "recipe.json").items()
                    if k != "face"
                )
                assert set(cap["frames"]) == ({"front"} if key == "style-only" else set(FRAMES))
                for view, data in cap["frames"].items():
                    path = folder / (view + ".png")
                    assert data["sha256"] == digest(path)
                    if view in ("front", "turn"):
                        archive(z, name + "/" + key + "/" + view + ".png", path.read_bytes())
                row = dict(
                    capture=cap,
                    settings=recipe["face"],
                    sampled=read(folder / "trace.json")["added"],
                    projected=fit["proposal"]["projected"],
                    measured=read(folder / "guide.json")["portrait"]["marks"],
                )
                row["error_px"] = marks_error(cell["marks"], row["projected"], cell["check"])
                with Image.open(folder / "front.png") as im:
                    row["diagnostics"] = anchor.compare(original, np.asarray(im.convert("RGB")))
                row["features"] = {"front": front["samples"][name]["front"][key]}
                if key != "style-only":
                    row["features"]["turn"] = turn["samples"][name]["turn"][key]
                if key != "v11":
                    row["style"] = recipe["style"]
                if key == "v12":
                    row["blender_file"] = digest(folder / "model.blend")
                    row["glb"] = digest(folder / "model.glb")
                variants[key] = row
            assert variants["v11"]["settings"] == variants["style-only"]["settings"]
            assert variants["v12"]["style"] == variants["style-only"]["style"]
            assert len({fingerprint(row["capture"]["camera"]) for row in variants.values()}) == 1
            assert (
                variants["v11"]["capture"]["frames"]["turn"]["camera"]
                == variants["v12"]["capture"]["frames"]["turn"]["camera"]
            )
            study["subjects"][name] = dict(
                inputs=inputs,
                holdout=cell["check"],
                new_character=name in HOLD,
                variants=variants,
                roles=mapping(variants),
            )
    study["frames_sha256"] = digest(output / "frames.zip")
    study["means"] = means(study)
    study["unseen_characters"] = means(study, HOLD)
    dump(output / "study.json", study)
    print(json.dumps(study["means"], indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--out", type=Path, help="New metrics directory. Defaults to <root>/evidence.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--blind", action="store_true")
    mode.add_argument("--metrics", type=Path, metavar="ONNX")
    args = parser.parse_args()
    if args.blind:
        blind(args.root)
    else:
        results(args.root, args.metrics, args.out or args.root / "evidence")
