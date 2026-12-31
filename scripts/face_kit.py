# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproduce the controlled builds, retain lossless frames and package the selected portrait rigs."""

import argparse
import hashlib
import json
import statistics
import zipfile
from pathlib import Path

from face_judge import ART, METHODS, SUBJECTS, VIEWS, digest, read, save, tally
from package import DIST, ROOT, VERSION
from style_kit import PORTRAITS, RECIPES, payload, viewer, write_zip

DOC = ROOT / "docs/v14"
EVIDENCE = ROOT / "results/v14"
BASE = DIST / "Astra-0.13.1-Recipes.zip"
EXT_OLD = DIST / "astra_modeler-0.13.1.zip"
CANDIDATES = EVIDENCE / "candidates.zip"
GAME = DIST / f"Astra-{VERSION}-Game.zip"
VIEWER = DIST / f"Astra-{VERSION}-Mio-ja.html"
BLENDER = "4.5.10 LTS"
FIRST = {
    "control": [],
    "shade": ["accents.py", "portrait_light.py", "iris.py", "paint.py"],
    "form": ["face.py", "facial_forms.py", "stage.py"],
}
OVERRIDES = {**FIRST, "control": ["face.py"], "shade": ["face.py", *FIRST["shade"]]}
LABELS = {"control": "現行", "shade": "陰影", "form": "立体"}
TITLES = {
    "Mio": "ミオ・水彩",
    "Sora": "ソラ・セル画",
    "Ink": "レイ・白黒漫画",
    "Cel": "ナオ・セル画",
    "Wash": "ナオ・水彩",
    "Jewel": "ナオ・ゲーム調",
}


def stamp(data):
    return hashlib.sha256(data).hexdigest()


def canonical(data):
    return stamp(json.dumps(data, sort_keys=True, separators=(",", ":")).encode())


def code(initial=False):
    """Full original add-on plus complete replacement files per condition."""
    assert digest(EXT_OLD) == "6c8bd540340bd8a25d9b13d86a16619c01252487c621aa0c0c67f62301171950"
    with zipfile.ZipFile(EXT_OLD) as z:
        original = {k: z.read(k) for k in z.namelist()}
    result = {}
    overrides = FIRST if initial else OVERRIDES
    archive = (EVIDENCE / "initial" / CANDIDATES.name) if initial else CANDIDATES
    with zipfile.ZipFile(archive) as z:
        expected = {method + "/atelier/" + file for method in METHODS for file in overrides[method]}
        assert set(z.namelist()) == expected | {"SHA256SUMS.txt"}
        for method in METHODS:
            runtime = original.copy()
            for file in overrides[method]:
                path = "atelier/" + file
                runtime[path] = z.read(method + "/" + path)
                compile(runtime[path], path, "exec")
            result[method] = runtime
    assert result["control"]["atelier/face.py"] == result["shade"]["atelier/face.py"]
    return result


def prepare(roots):
    with zipfile.ZipFile(EXT_OLD) as z:
        original = {k: z.read(k) for k in z.namelist()}
    assert len(roots) == 3
    changes = {}
    for key, folder in zip(METHODS, roots):
        addon = folder / "astra_modeler"
        src = {
            file.relative_to(addon).as_posix(): file.read_bytes()
            for file in addon.rglob("*")
            if file.is_file() and "__pycache__" not in file.parts
        }
        assert original.keys() <= src.keys()
        diff = {file: data for file, data in src.items() if original.get(file) != data}
        assert set(diff) == {"atelier/" + k for k in OVERRIDES[key]}, diff.keys()
        changes.update({key + "/" + file: blob for file, blob in diff.items()})
    write_zip(CANDIDATES, changes)
    for folder, files in zip(roots, code().values()):
        assert all((folder / "astra_modeler" / name).read_bytes() == blob for name, blob in files.items())


def replay(folder, initial=False):
    folder.mkdir(parents=True, exist_ok=False)
    for method, files in code(initial).items():
        for key, data in files.items():
            path = folder / method / "astra_modeler" / key
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(data)
        print(method, canonical({k: stamp(v) for k, v in files.items()}))


def comparison(base, other, method):
    diff = {}
    for label in ("vertices", "faces", "transform", "mesh", "normals", "uv", "keys", "colors"):
        diff[label] = sorted(k for k in base.keys() & other.keys() if base[k][label] != other[k][label])
    diff["extra"] = sorted(other.keys() - base.keys())
    assert not base.keys() - other.keys()
    if method == "shade":
        assert diff["colors"] and not any(v for k, v in diff.items() if k != "colors"), diff
    elif method == "form":
        assert all(k.startswith("Face.") for k in diff["mesh"] + diff["keys"] + diff["extra"])
        assert {"Face.Lip.Enamel", "Face.Lip.Tongue"} <= other.keys()
        assert "Joy" in other["Face.Head"]["keys"]
    return diff


def runs(source, method):
    images = {}
    rows = {}
    with zipfile.ZipFile(BASE) as old:
        for name in SUBJECTS:
            folder = source / method / name
            control = source / "control" / name
            record = read(folder / "capture.json")
            base = read(control / "capture.json")
            assert record["source"] == digest(ART / (name + ".png"))
            assert record["baseline"] == digest(BASE)
            assert (
                record["blender"] == BLENDER and record["render_samples"] == 6 and record["percent"] == 100
            )
            assert record["plan"] == base["plan"] and record["camera"] == base["camera"]
            assert set(record["frames"]) == set(VIEWS)
            for v in VIEWS:
                path = folder / (v + ".png")
                frame = record["frames"][v]
                assert frame["camera"] == base["frames"][v]["camera"] and digest(path) == frame["sha256"]
                images[name + "/" + v + ".png"] = path.read_bytes()
            audit = read(folder / "audit.json")
            assert audit["passed"] and not audit["errors"] and not audit["review"], (name, audit["review"])
            for file in ("recipe.json", "guide.json", "hair.json", "distance.json"):
                assert (folder / file).read_bytes() == old.read(name + "/" + file), (method, name, file)
            fp = read(folder / "fingerprints.json")
            row = {
                k: digest(folder / k)
                for k in (
                    "model.blend",
                    "model.glb",
                    "hair.blend",
                    "hair.json",
                    "distance.json",
                    "audit.json",
                )
            }
            rows[name] = dict(
                row,
                recipe=digest(folder / "recipe.json"),
                capture=record,
                pieces=len(fp),
                face_vertices=sum(v["vertices"] for k, v in fp.items() if k.startswith("Face.")),
                fields={
                    field: canonical({k: v[field] for k, v in fp.items()})
                    for field in next(iter(fp.values()))
                },
                changed=comparison(read(control / "fingerprints.json"), fp, method),
            )
    return images, rows


def retain(source, method):
    images, rows = runs(source, method)
    write_zip(EVIDENCE / ("frames-" + method + ".zip"), images)
    save(EVIDENCE / ("captures-" + method + ".json"), rows)


def means(data):
    return {
        key: {
            v: {
                k: round(statistics.fmean(data[n][v][key][k] for n in SUBJECTS), 6)
                for k in ("head", "inner")
            }
            for v in ("front", "turn")
        }
        for key in METHODS
    }


def study(*, version=VERSION):
    scores = tally(read(EVIDENCE / "order.json"), read(EVIDENCE / "ballots.json"))
    files = code()
    records = {method: read(EVIDENCE / ("captures-" + method + ".json")) for method in METHODS}
    subjects = {
        name: dict(image=digest(ART / (name + ".png")), runs={m: records[m][name] for m in METHODS})
        for name in SUBJECTS
    }
    features = read(EVIDENCE / "features.json")
    meta = dict(
        version=version,
        baseline_sha256=digest(EXT_OLD),
        recipe_pack_sha256=digest(BASE),
        sources={method: {p: stamp(v) for p, v in runtime.items()} for method, runtime in files.items()},
        winner=scores["ranking"][0],
        scores=scores,
        means=means(features["samples"]),
        subjects=subjects,
    )
    return meta


def recipes():
    with zipfile.ZipFile(BASE) as z:
        entries = {k: z.read(k) for k in z.namelist() if k != "SHA256SUMS.txt"}
    entries["README-ja.md"] = (DOC / "recipes-ja.md").read_bytes()
    write_zip(RECIPES, entries)


def package_models(source):
    report = study()
    winner = report["winner"]
    save(EVIDENCE / "study.json", report)
    files = {"README-ja.md": (DOC / "portraits-ja.md").read_bytes()}
    game = {"README-ja.md": (DOC / "game-ja.md").read_bytes()}
    for name in SUBJECTS:
        folder = source / winner / name
        prefix = name + "/"
        row = report["subjects"][name]["runs"][winner]
        for k in (
            "model.blend",
            "model.glb",
            "hair.blend",
            "hair.json",
            "guide.json",
            "recipe.json",
            "audit.json",
        ):
            if k in row:
                assert digest(folder / k) == row[k]
            files[prefix + k] = (folder / k).read_bytes()
        files[prefix + "export.json"] = payload(row["capture"]["game"])
        game[prefix + "model.glb"] = files.pop(prefix + "model.glb")
        game[prefix + "export.json"] = files[prefix + "export.json"]
    write_zip(PORTRAITS, files)
    write_zip(GAME, game)
    VIEWER.write_bytes(viewer(game["Mio/model.glb"], "ミオ・水彩"))
    recipes()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="task", required=True)
    sub.add_parser("prepare").add_argument("roots", type=Path, nargs=3)
    build = sub.add_parser("replay")
    build.add_argument("folder", type=Path)
    build.add_argument("--initial", action="store_true")
    keep = sub.add_parser("retain")
    keep.add_argument("source", type=Path)
    keep.add_argument("methods", nargs="+", choices=METHODS)
    sub.add_parser("pack").add_argument("source", type=Path)
    args = parser.parse_args()
    if args.task == "prepare":
        prepare(args.roots)
    elif args.task == "replay":
        replay(args.folder, args.initial)
    elif args.task == "retain":
        for method in args.methods:
            retain(args.source, method)
    else:
        package_models(args.source)


if __name__ == "__main__":
    main()
