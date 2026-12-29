# SPDX-License-Identifier: GPL-3.0-or-later
"""Save the tested, final recipes and recalculate the separate design exercises offline."""

import argparse
import json
import zipfile
from pathlib import Path

import atelier_masks
from atelier_challenge import LAYOUT, PICTURE, SOURCE, STAGES, TOOLS, assemble_evidence
from atelier_colour import check_channels, checked_capture
from atelier_examples import INPUTS, NAMES
from atelier_kit import hashes_in, project_archive
from atelier_report import ORDER, digest, read, verify_renderer, verify_study
from atelier_sora import ART, proof
from package import DIST, EXT, ROOT, SKILL, VERSION

RECIPE_ARCHIVE = DIST / f"Astra-{VERSION}-Recipes.zip"
RESULTS = ROOT / "results/v10"
DOC = ROOT / "docs/v10/recipes-ja.md"


def contents(study, new, colour):
    yield "README-ja.md", DOC
    for name in NAMES:
        yield name + ".json", study / name / "model/recipe.json"
    yield "Sora-Finish.json", study / "Sora/finish/recipe.json"
    yield "Kohaku.json", new / "model/recipe.json"
    yield "Kohaku-Colour.json", colour / "model/recipe.json"


def verify_recipes(path, initial, revision, challenge, paint):
    expect = {key + ".json": row["hashes"]["recipe.json"] for key, row in initial["characters"].items()}
    expect["Kohaku.json"] = challenge["stages"]["model"]["recipe_sha256"]
    expect["Kohaku-Colour.json"] = paint["products"]["recipe.json"]
    expect["Sora-Finish.json"] = revision["hashes"]["recipe.json"]
    expect["README-ja.md"] = digest(DOC)
    with zipfile.ZipFile(path) as z:
        assert hashes_in(z) == expect
        models = {key[:-5]: json.loads(z.read(key)) for key in expect if key.endswith(".json")}
    for key, r in models.items():
        assert r["format"] == "astra-atelier-1" and r["name"] == key.split("-")[0]
    painted = models["Kohaku-Colour"]
    assert len(painted.pop("paint")) == len(paint["operations"]) and painted == models["Kohaku"]
    print("FINAL RECIPES PASS", len(models))


def recount(bundle, prefix, cfg, earlier=None):
    # The hash of the binary reference mask has to stay the same for every variant.
    originals = {} if earlier is None else earlier
    for phase, row in cfg["records"].items():
        for view in ORDER:
            item = row[view]
            key = f"{prefix}/{phase}/{view}.png"
            assert bundle.getinfo(key).file_size < 200000
            sample = atelier_masks.read_mask(bundle.read(key))
            crop = cfg["guide"]["views"][view]["crop"]
            signature = atelier_masks.check_size(*sample, item, crop)
            assert originals.setdefault(view, signature) == signature, (prefix, phase, view)
    return originals


def check_colour(original, report):
    check_channels(report)
    assert report["inputs"]["recipe"] == original["stages"]["model"]["recipe_sha256"]
    assert report["inputs"]["paint"] == digest(SOURCE / "flight.svg")
    verify_renderer(SKILL, report["inputs"]["skill"])
    verify_renderer(EXT, report["inputs"]["addon"])
    assert report["inputs"]["height"] == 1800
    assert set(report["silhouette_changed"]) == {"front-aligned", "side-aligned", "back-aligned"}
    assert set(report["silhouette_changed"].values()) == {0}
    assert len(report["camera_changes"]) == 10
    assert all(report["camera_changes"][k] > 1 for k in ("chest", "hand"))
    assert len(report["operations"]) >= 20 and all(
        op.get("mapped_pixels", 0) > 0 or sum(op["vertices"].values()) > 0 for op in report["operations"]
    )
    assert {"hand", "bodice", "back"} <= {a.get("chart") for a in report["operations"]}
    assert set(report["poses"]) == {"model", "plain", "wave", "present", "bend", "reopen"}
    assert len(report["poses"]["model"]["shots"]) == 19
    assert all(p["triangles"] == original["game"]["triangles"] for p in report["poses"].values())
    for info in report["export"].values():
        for attr in ("joints", "triangles", "animated", "targets", "textures"):
            assert info[attr] == original["game"][attr], attr
    print("Verified paint and matching cameras", len(report["operations"]))


def inspect(target=RESULTS, recipes=RECIPE_ARCHIVE):
    main = read(target / "study.json")
    second = read(target / "revision.json")
    fresh = read(target / "kohaku.json")
    paint = read(target / "colour.json")
    check_colour(fresh, paint)
    assert fresh["software"] == {p.name: digest(p) for p, _ in TOOLS} == {p.name: h for p, h in TOOLS}
    assert fresh["inputs"] == {
        p.name: digest(p) for p in (SOURCE / "design.py", PICTURE, LAYOUT, SOURCE / "kite.svg")
    }
    assert list(fresh["stages"]) == list(STAGES)
    rows = fresh["stages"]
    assert [sum(row["counts"].values()) for row in rows.values()] == [13, 44, 73]
    assert all(row["body"] == rows["mass"]["body"] for row in rows.values())
    assert fresh["change"]["only"] == "Hook"
    assert fresh["change"]["before"]["fraction"] > fresh["change"]["after"]["fraction"]
    assert rows["model"]["worst_iris"] == fresh["change"]["after"]
    assert fresh["game"]["triangles"] == rows["model"]["triangles"]
    assert not fresh["game"]["skipped"]
    assert set(fresh["reopen"]) == {"wave", "bend", "present", "reopen"}
    source = main["characters"]["Sora"]
    verify_study(second["skill"])
    assert second["source"] == digest(ART / "design.py")
    assert second["input_recipe"] == source["hashes"]["recipe.json"]
    assert second["image"] == source["image_sha256"]
    assert set(second["checks"]) == {"finish", "finish-wave", "finish-bend", "finish-present"}
    deltas = {
        row["view"].removesuffix("-aligned"): row
        for row in second["comparison"]["pairs"]
        if row["mode"] == "aligned"
    }
    assert set(deltas) == set(ORDER)
    for view, record in deltas.items():
        assert source["shape"]["model"][view]["iou"] == record["before_iou"]
        assert second["shape"][view]["iou"] == record["after_iou"]
        assert record["after_iou"] - record["before_iou"] == record["delta_iou"]

    guide = read(INPUTS / "sora-guide.json")
    with zipfile.ZipFile(target / "masks.zip") as bundle:
        sora = recount(bundle, "Sora", dict(records={"model": source["shape"]["model"]}, guide=guide))
    with zipfile.ZipFile(target / "extra-masks.zip") as bundle:
        assert len(bundle.infolist()) == 12
        recount(bundle, "Sora", dict(records={"finish": second["shape"]}, guide=guide), sora)
        recount(
            bundle,
            "Kohaku",
            dict(records={k: v["comparison"] for k, v in rows.items()}, guide=read(LAYOUT)),
        )
    print("Verified separate design studies and 12 masks")
    verify_recipes(recipes, main, second, fresh, paint)


def save(study, new, colour, target, recipes):
    if recipes.exists() or recipes.is_symlink():
        raise FileExistsError(recipes)
    main = read(target / "study.json")
    clone = proof(study / "Sora")
    challenge = assemble_evidence(new)
    assert clone == read(study / "Sora/revision-proof.json")
    assert challenge == read(new / "evidence.json")
    paint = checked_capture(new, colour)
    check_colour(challenge, paint)
    for name, data in [("revision", clone), ("kohaku", challenge), ("colour", paint)]:
        with (target / (name + ".json")).open("x", encoding="utf-8") as stream:
            json.dump(data, stream, indent=2, ensure_ascii=False, allow_nan=False)
            stream.write("\n")
    project_archive(
        recipes,
        contents(study, new, colour),
        lambda path: verify_recipes(path, main, clone, challenge, paint),
    )
    with zipfile.ZipFile(target / "extra-masks.zip", "x") as bundle:
        parts = [("Sora", study / "Sora", ("finish",)), ("Kohaku", new, STAGES)]
        for subject, folder, stages in parts:
            for stage in stages:
                for view in ORDER:
                    info = zipfile.ZipInfo(f"{subject}/{stage}/{view}.png", (2026, 1, 1, 0, 0, 0))
                    blob = (folder / stage / (view + "-delta.png")).read_bytes()
                    bundle.writestr(info, blob, compress_type=zipfile.ZIP_DEFLATED)
    inspect(target, recipes)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Keep assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("challenge", type=Path)
    parser.add_argument("colour", type=Path)
    parser.add_argument("destination", type=Path, nargs="?", default=RESULTS)
    parser.add_argument("--recipes", type=Path, help="New path for the exact JSON recipe bundle")
    args = parser.parse_args()
    target = args.recipes or args.destination / RECIPE_ARCHIVE.name
    save(args.study, args.challenge, args.colour, args.destination, target)
