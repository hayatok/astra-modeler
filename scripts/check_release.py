# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline release checks for Astra 0.11.0. Requires only the Python standard library."""

import base64
import hashlib
import itertools
import json
import re
import struct
import zipfile
from pathlib import Path

from package import DIST, EXT, GODOT, ROOT, SKILL, SOURCE, VERSION, package
from portrait_kit import PORTRAITS, RECIPES, REVIEW, VIEWER, viewer
from portrait_report import (
    ART,
    EVIDENCE,
    SUBJECTS,
    VARIANTS,
    digest,
    marks_error,
    means,
    read,
    regions,
    score,
)
from release import COLLECTION, files, sums, verify_bundle

DOC = ROOT / "docs/v11"
BLENDER = "4.5.10 LTS"
TARGETS = {"Joy", "Blink", "Look.L", "Look.R", "Concern", "Rest", "Resolve"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def check_hashes():
    seen = set()
    for line in (ROOT / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        signature, name = line.split("  ", 1)
        path = ROOT / name
        assert (
            name not in seen
            and path.is_file()
            and not path.is_symlink()
            and path.resolve().is_relative_to(ROOT)
        ), name
        assert digest(path) == signature, name
        seen.add(name)
    required = [
        ROOT / "README.md",
        ROOT / "README-ja.md",
        ROOT / "codex/SKILL.md",
        ROOT / ".github/workflows/publish.yml",
        Path(__file__).resolve(),
        ROOT / "scripts/release.py",
        DIST / "astra_modeler-0.10.0.zip",
        EXT,
        SKILL,
        GODOT,
        RECIPES,
        PORTRAITS,
        VIEWER,
        REVIEW,
    ]
    for folder in (DOC, ART, EVIDENCE):
        required.extend(p for p in folder.iterdir() if p.is_file())
    for path in required:
        assert path.relative_to(ROOT).as_posix() in seen, path
    print("Checksums verified", len(seen))


def documentation(study):
    assets = files()
    verify_bundle(assets)
    start = f"Astra-{VERSION}-Start-ja.html"
    links = set(re.findall(r'href="([^"]+)"', assets[start].decode("utf-8")))
    assert links == (set(assets) - {start, COLLECTION}) | {"SHA256SUMS.txt"}
    notes = (DOC / "release-ja.md").read_text(encoding="utf-8")
    for name in [*assets, "SHA256SUMS.txt"]:
        assert (
            f"](https://github.com/hayatok/astra-modeler/releases/download/v{VERSION}/{name})" in notes
        ), name
    prefix = f"https://raw.githubusercontent.com/hayatok/astra-modeler/v{VERSION}/docs/v11/"
    for plate in ("front", "default", "turn", "eyes"):
        assert prefix + plate + ".jpg" in notes
        assert (DOC / (plate + ".jpg")).read_bytes().startswith(b"\xff\xd8")
    for path in [
        ROOT / "README.md",
        ROOT / "README-ja.md",
        *DOC.glob("*.md"),
        SOURCE / "ATELIER-ja.md",
        ROOT / "codex/SKILL.md",
    ]:
        page = path.read_text(encoding="utf-8")
        assert VERSION in page, path
        for link in re.findall(r"\[[^\]]+\]\(([^)\s]+)\)", page):
            if link.startswith(("https://", "#")):
                continue
            out = (path.parent / link.split("#", 1)[0]).resolve()
            assert out.exists() and out.is_relative_to(ROOT), (path, link)
    results = (DOC / "results-ja.md").read_text(encoding="utf-8")
    for variant, row in study["means"].items():
        overlap = row["overlap"]["120"]
        part = f"| {row['common']:.2f} px | {row['pupils']:.2f} px | {overlap['eyes']:.1%} |"
        assert part + f" {overlap['brows']:.1%} | {overlap['mouth']:.1%} |" in results, variant
        assert variant == "trace" or part in notes, variant
    print("Public documentation, figures, download links and measurements verified")


def archive_manifest(z):
    names = z.namelist()
    assert len(names) == len(set(names)) and not z.testzip()
    assert all(
        not name.startswith("/") and "\\" not in name and ".." not in name.split("/") for name in names
    )
    values = {k: z.read(k) for k in names if k != "SHA256SUMS.txt"}
    assert sums(values) == z.read("SHA256SUMS.txt")
    return values


def evidence():
    study = read(EVIDENCE / "study.json")
    assert study["version"] == VERSION and study["baseline"] == "0.10.0"
    assert digest(DIST / "astra_modeler-0.10.0.zip") == study["baseline_sha256"]
    assert tuple(study["subjects"]) == SUBJECTS
    assert digest(EVIDENCE / "regions.zip") == study["regions_sha256"]
    expected = set()
    with zipfile.ZipFile(EVIDENCE / "regions.zip") as z:
        for name, entry in study["subjects"].items():
            base = read(ART / (name + "-guide.json"))["portrait"]
            add = read(ART / (name + "-details.json"))
            paths = [ART / (name + s) for s in (".png", ".json", "-guide.json", "-details.json")]
            assert entry["inputs"] == {path.name: digest(path) for path in paths}
            assert struct.unpack_from(">II", paths[0].read_bytes(), 16) == (1774, 887)
            observed = base["marks"]
            assert base["crop"] == [0, 0, 887, 887] and len(observed) == 28
            assert set(entry["holdout"]) == set(base["check"]) == {"pupil.L", "pupil.R"}
            assert not (set(observed) & set(add["marks"]))
            assert entry["regions"] == regions(observed)
            assert tuple(entry["variants"]) == VARIANTS
            corners = [observed[k + "." + s] for k in ("inner", "outer") for s in ("L", "R")]
            x, y = [sum(p[i] for p in corners) / 4 for i in (0, 1)]
            camera = dict(yaw=0, pitch=0, roll=0, scale=(observed["chin"][1] - y) / 47, offset=[x, y])

            def pixels(phase):
                parts = {}
                for kind, boxes in entry["regions"].items():
                    key = f"{name}/{phase}/{kind}.u8"
                    expected.add(key)
                    parts[kind] = z.read(key)
                    assert len(parts[kind]) == sum((x1 - x0) * (y1 - y0) for x0, y0, x1, y1 in boxes)
                return parts

            reference = pixels("drawing")
            turn = entry["variants"]["base"]["capture"]["frames"]["turn"]["camera"]
            for phase, row in entry["variants"].items():
                cap = row["capture"]
                assert cap["blender"] == BLENDER and cap["render_samples"] == 8
                assert (
                    cap["seed"] == entry["inputs"][name + ".json"]
                    and cap["guide"] == entry["inputs"][name + "-guide.json"]
                )
                assert cap["camera"] == cap["frames"]["front"]["camera"] == camera
                assert cap["frames"]["turn"]["camera"] == turn and turn["yaw"] == 35
                for frame in cap["frames"].values():
                    assert re.fullmatch("[0-9a-f]{64}", frame["sha256"])
                marks = observed if phase != "finish" else {**observed, **add["marks"]}
                assert all(row["measured"][k] == p for k, p in marks.items())
                assert set(row["projected"]) == set(row["measured"])
                assert set(row["measured"]) - set(marks) == set(row["sampled"])
                assert not set(row["sampled"]).intersection(marks)
                if phase in ("base", "fit"):
                    assert not row["sampled"]
                if phase == "eyes":
                    assert not any(k.startswith("brow") for k in row["sampled"])
                assert row["error_px"] == marks_error(observed, row["projected"], base["check"])
                assert row["ink"] == score(pixels(phase), reference)
            baseline = entry["variants"]["base"]
            improved = entry["variants"]["fit"]
            assert improved["error_px"]["common"] < baseline["error_px"]["common"]
            assert improved["ink"]["120"]["eyes"]["iou"] > baseline["ink"]["120"]["eyes"]["iou"]
        assert set(z.namelist()) == expected and len(expected) == len(z.namelist())
    assert study["means"] == means(study)
    assert study["means"]["eyes"]["pupils"] < study["means"]["fit"]["pupils"]
    print("Recomputed common and held-out RMS and three thresholds from", len(expected), "pixel buffers")
    return study


def eyelids():
    test = read(EVIDENCE / "eyelids.json")
    assert test["blender"] == BLENDER and [r["model"] for r in test["results"]] == list(SUBJECTS)
    cases = set(
        itertools.product(
            ["Center", "Look.L", "Look.R"], ["Rest", "Joy", "Concern", "Resolve"], [0, 0.5, 0.8, 1]
        )
    )
    for subject in test["results"]:
        rows = subject["measurements"]
        assert len(rows) == 48 and {(r["gaze"], r["mood"], r["blink"]) for r in rows} == cases
        for row in rows:
            assert row["passed"] and not row["self_hits"]
            assert set(row["sides"]) == {"-37", "37"} and len(row["visible"]) == 12
            if row["blink"] == 1:
                assert not any(row["visible"].values()) and not any(row["sides"].values())
            elif row["blink"] == 0:
                assert all(row["visible"].values())
            else:
                assert all(row["visible"]["Face." + suffix + ".Eye.Iris"] > 0 for suffix in ("L", "R"))
    print("Verified 192 blink, gaze and expression combinations")


def glb(raw, game):
    assert len(raw) == game["bytes"]
    magic, version, size, length, kind = struct.unpack_from("<4sIIII", raw)
    assert (magic, version, size, kind) == (b"glTF", 2, len(raw), 0x4E4F534A)
    header = json.loads(raw[20 : 20 + length])
    assert len(header["skins"]) == len(header["meshes"]) == len(header["animations"]) == 1
    assert len(header["skins"][0]["joints"]) == game["joints"]
    assert header["animations"][0]["name"] == "Wave"
    mesh = header["meshes"][0]
    assert set(mesh["extras"]["targetNames"]) == set(game["targets"]) == TARGETS
    primitive = mesh["primitives"][0]
    assert len(primitive["targets"]) == len(TARGETS)
    assert header["accessors"][primitive["indices"]]["count"] == game["triangles"] * 3
    assert header["accessors"][primitive["attributes"]["POSITION"]]["count"] == game["vertices"]
    assert all("uri" not in row for row in header["buffers"] + header["images"])
    assert len(header["images"]) == game["textures"] == 1
    assert game["animated"] and not game["skipped"]


def models(study):
    validator = read(EVIDENCE / "gltf.json")["subjects"]
    checks = read(EVIDENCE / "roundtrip.json")
    assert checks["blender"] == BLENDER
    imported = {row["name"]: row for row in checks["subjects"]}
    assert set(validator) == set(imported) == set(SUBJECTS)
    with zipfile.ZipFile(RECIPES) as z:
        recipes = archive_manifest(z)
    with zipfile.ZipFile(PORTRAITS) as z:
        scenes = archive_manifest(z)
    assert scenes["README-ja.md"] == (DOC / "portraits-ja.md").read_bytes()
    assert recipes["README-ja.md"] == (DOC / "recipes-ja.md").read_bytes()
    assert len(scenes) == 1 + len(SUBJECTS) * 6 and len(recipes) == 1 + len(SUBJECTS) * 8
    for name in SUBJECTS:
        row = study["subjects"][name]["variants"]["finish"]
        prefix = name + "/"
        for ext in (".json", ".png", "-guide.json", "-details.json"):
            path = name + ext
            assert recipes[prefix + path] == (ART / path).read_bytes()
        for key in ("recipe.json", "guide.json"):
            assert recipes[prefix + key] == scenes[prefix + key]
        recipe = json.loads(recipes[prefix + "recipe.json"])
        guide = json.loads(recipes[prefix + "guide.json"])["portrait"]
        assert len(recipe["face"]) == 49 and recipe["face"] == row["settings"]
        assert guide["marks"] == row["measured"] and guide["check"] == study["subjects"][name]["holdout"]
        trace = json.loads(recipes[prefix + "trace.json"])
        assert trace["source_sha256"] == study["subjects"][name]["inputs"][name + ".png"]
        assert trace["added"] == {k: row["measured"][k] for k in row["sampled"]}
        fit = json.loads(recipes[prefix + "fit.json"])["portrait"]
        assert fit["proposal"]["projected"] == row["projected"]
        assert not set(fit["holdout"]).intersection(fit["fit"])
        assert fit["camera"] == guide["camera"] == row["capture"]["camera"]
        assert all(
            r["uses_holdout"] == bool(set(r["keys"]) & set(fit["holdout"])) for r in row["intervals"]
        )
        audit = json.loads(scenes[prefix + "audit.json"])
        assert audit["passed"] and not audit["errors"] and audit["body"]["components"] == 1
        game = json.loads(scenes[prefix + "export.json"])
        assert game == row["capture"]["game"]
        report, geo = validator[name], imported[name]
        assert not report["numErrors"] and not report["numWarnings"]
        assert game["triangles"] == audit["triangles"] == report["triangles"] == geo["triangles"]
        assert set(geo["targets"]) == TARGETS
        distances = geo["max_distance_metres"]
        assert set(distances) == {"0", "105", "129", "246"} and all(
            0 <= d < 0.000008 for d in distances.values()
        )
        assert sha(scenes[prefix + "model.blend"]) == row["blender_file"] == geo["blend_sha256"]
        data = scenes[prefix + "model.glb"]
        assert sha(data) == row["glb"] == report["sha256"] == geo["glb_sha256"]
        glb(data, game)
    assert viewer(scenes["Ruri/model.glb"]) == VIEWER.read_bytes()
    print("Verified all native scenes, source art, recipes, GLBs, validator and reimport evidence")


def gallery(study):
    html = REVIEW.read_text(encoding="utf-8")
    template = Path(__file__).with_name("portrait_gallery.html").read_text(encoding="utf-8")
    start, tail = template.split("__PORTRAITS__")
    assert html.startswith(start) and html.endswith(tail) and "default-src 'none'" in html
    items = json.loads(html[len(start) : -len(tail)])
    assert tuple(items) == SUBJECTS
    for name, person in items.items():
        expected = {"art.front", "art.turn"}
        for phase, results in study["subjects"][name]["variants"].items():
            expected.update(phase + "." + k for k in results["capture"]["frames"])
            dist = results["error_px"]
            numbers = [
                dist["common"],
                dist["pupils"],
                *[results["ink"]["120"][region]["iou"] for region in ("eyes", "brows", "mouth")],
            ]
            assert numbers == person["scores"][phase]
        assert set(person["images"]) == expected
        for image in person["images"].values():
            mimetype, data = image.split(",", 1)
            assert mimetype == "data:image/jpeg;base64"
            raw = base64.b64decode(data, validate=True)
            assert raw.startswith(b"\xff\xd8") and raw.endswith(b"\xff\xd9")
    print("Verified offline gallery, images and displayed scores")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Do not skip assertions")
    check_hashes()
    for archive in (EXT, SKILL, GODOT):
        package(archive, validate=True)
    study = evidence()
    models(study)
    eyelids()
    gallery(study)
    documentation(study)
    print("RELEASE PASS", VERSION)
