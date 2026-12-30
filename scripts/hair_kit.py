# SPDX-License-Identifier: GPL-3.0-or-later
"""Package the final editable designs and record the matched camera experiment."""

import argparse
import json
import statistics
import zipfile
from pathlib import Path

from package import DIST, ROOT, VERSION
from portrait_report import digest, read
from style_kit import PORTRAITS, RECIPES, payload, viewer, write_zip
from style_report import ART, SUBJECTS, dump

DOC = ROOT / "docs/v131"
CUTS = ROOT / "examples/cuts"
EVIDENCE = ROOT / "results/v131"
VARIANTS = ("baseline", "initial", "v131")
FRAMES = ("front", "turn")
WIDE = ("wide", "far", "back")
ADDITIONAL = ("high", "crown", "side")
BASE = DIST / "Astra-0.13.0-Recipes.zip"
EXT_OLD = DIST / "astra_modeler-0.13.0.zip"
GAME = DIST / f"Astra-{VERSION}-Game.zip"
VIEWER = DIST / f"Astra-{VERSION}-Mio-ja.html"
PREVIOUS = ROOT / "results/v13/study.json"


def means(study):
    result = {}
    for run in VARIANTS:
        values = {}
        for view in FRAMES:
            for region in ["head", "inner"]:
                values[view + "_" + region] = round(
                    statistics.fmean(study["features"]["samples"][n][view][run][region] for n in SUBJECTS),
                    6,
                )
        values["outline_px"] = round(
            statistics.fmean(study["subjects"][n]["outline"][run]["mean_px"] for n in SUBJECTS), 3
        )
        result[run] = values
    return result


def recipes(source):
    files = {
        "README-ja.md": (DOC / "recipes-ja.md").read_bytes(),
        "adjustments.json": (CUTS / "adjustments.json").read_bytes(),
    }
    for name in SUBJECTS:
        cur = source / "v131" / name
        prefix = name + "/"
        for key in ("recipe", "guide", "measurement", "distance", "hair"):
            files[prefix + key + ".json"] = (cur / (key + ".json")).read_bytes()
        files[prefix + name + ".png"] = (ART / (name + ".png")).read_bytes()
        files[prefix + "seed.json"] = (CUTS / (name + ".json")).read_bytes()
        files[prefix + "initial.json"] = (source / "initial" / name / "recipe.json").read_bytes()
    write_zip(RECIPES, files)


def models(source):
    files = {"README-ja.md": (DOC / "portraits-ja.md").read_bytes()}
    for name in SUBJECTS:
        cur = source / "v131" / name
        prefix = name + "/"
        for key in (
            "model.blend",
            "model.glb",
            "hair.blend",
            "hair.json",
            "recipe.json",
            "guide.json",
            "audit.json",
        ):
            files[prefix + key] = (cur / key).read_bytes()
        files[prefix + "export.json"] = payload(read(cur / "capture.json")["game"])
    game = {"README-ja.md": (DOC / "game-ja.md").read_bytes()}
    for name in SUBJECTS:
        game[name + "/model.glb"] = files.pop(name + "/model.glb")
        game[name + "/export.json"] = files[name + "/export.json"]
    write_zip(PORTRAITS, files)
    write_zip(GAME, game)
    VIEWER.write_bytes(viewer(game["Mio/model.glb"], "ミオ・水彩"))


def evidence(source):
    EVIDENCE.mkdir(exist_ok=True)
    from hair_report import measure, outline, rgb

    info = dict(
        version=VERSION,
        baseline_sha256=digest(EXT_OLD),
        recipe_pack_sha256=digest(BASE),
        features=read(source / "features.json"),
        subjects={},
        baseline_study_sha256=digest(PREVIOUS),
        interpretation="Matched 0.13.0 and 0.13.1 renders of six drawings of four identities. Identical final recipes, including hair. All six informed development. Initial is a secondary 0.13.1 run with the archived pre-adjustment parameters. Metrics are descriptive, not preferences.",
    )
    frames = {}
    boundaries = {}
    previous = read(PREVIOUS)
    with zipfile.ZipFile(BASE) as base:
        for name in SUBJECTS:
            recipe = json.loads(base.read(name + "/recipe.json"))
            guide = json.loads(base.read(name + "/guide.json"))
            source_image = ART / (name + ".png")
            ref = rgb(source_image)
            boundaries[name] = dict(reference=outline(ref).tolist())
            subject = dict(
                image=digest(source_image),
                outline={},
                runs={},
                adjustments=read(CUTS / "adjustments.json")[name],
            )
            for run in VARIANTS:
                folder = source / run / name
                capture = read(folder / "capture.json")
                cfg = read(folder / "recipe.json")
                assert read(folder / "guide.json") == guide
                assert capture["source"] == subject["image"]
                assert capture["render_samples"] == 6 and capture["percent"] == 100
                assert capture["camera"] == guide["portrait"]["camera"]
                if run == "baseline":
                    # The released 0.13.0 renders carry the hash of the
                    # 0.12.0 input that originally produced those recipes.
                    archived = previous["subjects"][name]["runs"]["v13"]["capture"]
                    assert capture["plan"] == archived["plan"]
                    assert capture["frames"] == archived["frames"]
                    assert capture["baseline"] in (
                        previous["recipe_pack_sha256"],
                        info["recipe_pack_sha256"],
                    )
                else:
                    assert capture["baseline"] == info["recipe_pack_sha256"]
                assert all(
                    cfg[k] == value
                    for k, value in recipe.items()
                    if k not in ("hair", "locks", "lock_style")
                )
                if run == "baseline":
                    assert cfg == recipe
                else:
                    assert not cfg["locks"] and not cfg["lock_style"]
                    assert cfg["hair"]["construction"] == "contour"
                    assert cfg["hair_outline"] == read(folder / "measurement.json")["hair_outline"]
                row = dict(capture=capture, recipe=digest(folder / "recipe.json"))
                if run == "v131":
                    for f in (
                        "model.blend",
                        "hair.blend",
                        "model.glb",
                        "hair.json",
                        "audit.json",
                        "distance.json",
                    ):
                        row[f] = digest(folder / f)
                    checks = read(folder / "audit.json")
                    assert checks["passed"] and not checks["review"], (name, checks["review"])
                    automatic = read(source / "initial" / name / "recipe.json")
                    automatic["hair"].update(subject["adjustments"]["after_fit"])
                    assert automatic == cfg == recipe
                for view, details in capture["frames"].items():
                    path = folder / (view + ".png")
                    assert digest(path) == details["sha256"]
                    if view in FRAMES:
                        frames[f"{name}/{run}/{view}.png"] = path.read_bytes()
                    if run != "baseline" and view in (*FRAMES, *WIDE):
                        assert (
                            subject["runs"]["baseline"]["capture"]["frames"][view]["camera"]
                            == details["camera"]
                        )
                img = rgb(folder / "front.png")
                subject["outline"][run] = measure(img, ref)
                boundaries[name][run] = outline(img).tolist()
                subject["runs"][run] = row
            info["subjects"][name] = subject
    write_zip(EVIDENCE / "frames.zip", frames)
    (EVIDENCE / "boundaries.json").write_text(
        json.dumps(boundaries, separators=(",", ":")) + "\n", encoding="utf-8"
    )
    info["means"] = means(info)
    print(json.dumps(info["means"], indent=2))
    dump(EVIDENCE / "study.json", info)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--only", choices=("evidence", "recipes", "models"))
    args = parser.parse_args()
    for task in (recipes, models, evidence):
        if not args.only or task.__name__ == args.only:
            task(args.source)
