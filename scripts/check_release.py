# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline release checks for Astra 0.12.0. Requires only the Python standard library."""

import base64
import hashlib
import itertools
import json
import re
import struct
import zipfile
from pathlib import Path

from package import DIST, EXT, GODOT, ROOT, SKILL, SOURCE, VERSION, package
from release import COLLECTION, files, sums, verify_bundle
from style_kit import PORTRAITS, RECIPES, REVIEW, VIEWER, viewer
from style_report import (
    ART,
    EVIDENCE,
    FRAMES,
    HOLD,
    SUBJECTS,
    VARIANTS,
    digest,
    mapping,
    marks_error,
    means,
    read,
)

DOC = ROOT / "docs/v12"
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
        DIST / "astra_modeler-0.11.0.zip",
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
    prefix = f"https://raw.githubusercontent.com/hayatok/astra-modeler/v{VERSION}/docs/v12/"
    for plate in ("front", "turn", "looks", "expressions", "finish"):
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
        part = f"| {row['front_head']:.4f} | {row['front_inner']:.4f} | {row['face12']:.2f} | {row['holdout_px']:.2f} px |"
        assert part in results and part in notes, variant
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
    assert study["version"] == VERSION and study["baseline"] == "0.11.0"
    assert study["baseline_sha256"] == digest(DIST / "astra_modeler-0.11.0.zip")
    assert tuple(study["subjects"]) == SUBJECTS
    assert study["frames_sha256"] == digest(EVIDENCE / "frames.zip")
    assert set(read(ART / "prompts.json")["prompts"]) == set(SUBJECTS)
    expected = set()
    with zipfile.ZipFile(EVIDENCE / "frames.zip") as z:
        for name, entry in study["subjects"].items():
            paths = [ART / (name + s) for s in (".png", ".json", "-guide.json")]
            assert entry["inputs"] == {path.name: digest(path) for path in paths}
            assert struct.unpack_from(">II", paths[0].read_bytes(), 16) == (1774, 887)
            guide = read(paths[-1])["portrait"]
            observed = guide["marks"]
            assert guide["crop"] == [0, 0, 887, 887] and len(observed) >= 28
            assert entry["new_character"] == (name in HOLD)
            assert set(entry["holdout"]) == set(guide["check"]) == {"pupil.R", "pupil.L"}
            variants = entry["variants"]
            assert tuple(variants) == VARIANTS and entry["roles"] == mapping(variants)
            corners = [observed[k + "." + s] for k in ("inner", "outer") for s in ("L", "R")]
            x, y = [sum(p[i] for p in corners) / 4 for i in (0, 1)]
            camera = dict(yaw=0, pitch=0, roll=0, scale=(observed["chin"][1] - y) / 47, offset=[x, y])
            previous = variants["v11"]
            treatment = variants["style-only"]
            final = variants["v12"]
            for field in ("sampled", "settings", "projected", "measured", "error_px"):
                assert previous[field] == treatment[field], (name, field)
            assert final["style"] == treatment["style"]
            assert final["style"]["preset"] == {"Sora": "cel", "Mio": "wash"}.get(name, name.lower())
            for phase, row in variants.items():
                cap = row["capture"]
                assert cap["blender"] == BLENDER and cap["render_samples"] == 6
                assert cap["seed"] == entry["inputs"][name + ".json"]
                assert cap["guide"] == entry["inputs"][name + "-guide.json"]
                assert cap["camera"] == cap["frames"]["front"]["camera"] == camera
                assert set(cap["frames"]) == ({"front"} if phase == "style-only" else set(FRAMES))
                for kind, frame in cap["frames"].items():
                    assert re.fullmatch("[0-9a-f]{64}", frame["sha256"])
                    assert previous["capture"]["frames"][kind]["camera"] == frame["camera"]
                    if kind == "turn":
                        assert frame["camera"]["yaw"] == 35
                    if kind in ("front", "turn"):
                        key = f"{name}/{phase}/{kind}.png"
                        raw = z.read(key)
                        expected.add(key)
                        assert sha(raw) == frame["sha256"]
                        assert struct.unpack_from(">II", raw, 16) == (887, 887)
                        pair = row["features"][kind]
                        assert set(pair) == {"head", "inner"} and all(-1 <= v <= 1 for v in pair.values())
                assert row["measured"] == {**observed, **row["sampled"]}
                assert set(row["projected"]) == set(row["measured"])
                assert not set(row["sampled"]).intersection(observed)
                assert row["error_px"] == marks_error(observed, row["projected"], guide["check"])
                signals = row["diagnostics"]
                assert signals["reference"] == previous["diagnostics"]["reference"]
                assert set(signals["thumbnail_error"]) == {"12", "30"}
                for cue in signals["cues"]:
                    assert cue["delta"] == round(cue["render"] - cue["reference"], 5)
        assert sorted(expected) == sorted(z.namelist()) and len(expected) == 30
    assert study["means"] == means(study) and study["unseen_characters"] == means(study, HOLD)
    design = read(EVIDENCE / "design.json")
    assert design["subject"] == "Jewel" and design["archive"] == digest(EVIDENCE / "design.zip")
    with zipfile.ZipFile(EVIDENCE / "design.zip") as trial:
        assert set(trial.namelist()) == {f"round{i}.png" for i in (2, 3, 4)}
        for key, step in design["steps"].items():
            if key.startswith("round"):
                assert sha(trial.read(key + ".png")) == step["sha256"]
            else:
                original = study["subjects"]["Jewel"]["variants"][key]
                assert step["features"] == original["features"]["front"]
                assert step["sha256"] == original["capture"]["frames"]["front"]["sha256"]
    observer(study)
    print("Verified 30 source renders, fixed cameras, paired conditions, reserved points and aggregates")
    return study


def observer(study):
    from astra_modeler.atelier.ballot import AXES, order
    from astra_modeler.spec import fingerprint

    data = read(EVIDENCE / "followup.json")
    assert data["version"] == VERSION and data["archive"] == digest(EVIDENCE / "iterations.zip")
    reviews = read(EVIDENCE / "observer.json")["answers"]
    assert tuple(reviews) == SUBJECTS
    assert data["manual"]["inputs"] == read(ART / "Mio-retouch.json")
    counts = {k: [0, 0, 0] for k in AXES}
    with zipfile.ZipFile(EVIDENCE / "iterations.zip") as z:
        names = set()
        for name, sha256 in data["manual"]["frames"].items():
            assert sha(z.read(name)) == sha256
            names.add(name)
        for name, opinion in reviews.items():
            record = data["observed"][name]
            images = record["images"]
            roles = record["roles"]
            assert opinion["format"] == "astra-opinion-1" and opinion["review_id"] == fingerprint(images)
            assert opinion["reason"].strip() and set(opinion["ratings"]) == set(roles) == {"A", "B"}
            assert images["reference.png"] == study["subjects"][name]["inputs"][name + ".png"]
            reverse = {v: k for k, v in roles.items()}
            assert set(reverse) == {"v11", "v12"}
            before, after = [reverse[v] for v in ("v11", "v12")]
            assert ("before" if before == "A" else "after") == order(
                images[before + "-front.png"], images[after + "-front.png"]
            )[0]
            for label, v in roles.items():
                row = study["subjects"][name]["variants"][v]
                for view in ("front", "turn"):
                    h = images[label + "-" + view + ".png"]
                    if h != row["capture"]["frames"][view]["sha256"]:
                        key = name + "/" + view + ".png"
                        names.add(key)
                        assert v == "v12" and sha(z.read(key)) == h
                votes = opinion["ratings"][label]
                assert set(votes) == set(AXES)
                assert all(type(n) is int and 1 <= n <= 5 for n in votes.values())
            for axis in AXES:
                delta = opinion["ratings"][after][axis] - opinion["ratings"][before][axis]
                counts[axis][0 if delta > 0 else 1 if delta == 0 else 2] += 1
        assert sorted(names) == sorted(z.namelist())
    print("Verified original observer packet identities. Wins / ties / losses", counts)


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
    print("Verified 288 blink, gaze and expression combinations")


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
    assert len(scenes) == 1 + len(SUBJECTS) * 6 and len(recipes) == 2 + len(SUBJECTS) * 8
    test = read(EVIDENCE / "recipes.json")
    assert test["addon"] == digest(EXT) and test["archive"] == digest(RECIPES)
    artist = json.loads(recipes["Mio/recipe.json"])
    for group, changes in read(ART / "Mio-retouch.json").items():
        artist[group].update(changes)
    assert artist == json.loads(recipes["Mio/artist.json"])
    for name in SUBJECTS:
        row = study["subjects"][name]["variants"]["v12"]
        prefix = name + "/"
        for ext in (".json", ".png", "-guide.json"):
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
        look = json.loads(recipes[prefix + "style.json"])
        assert look["format"] == "astra-style-1" and recipe["style"] == row["style"]
        assert all(recipe["style"][k] == v for k, v in look["suggested"].items())
        assert look["source_sha256"] == trace["source_sha256"]
        item = test["examples"][prefix + "recipe.json"]
        assert item["recipe"] == sha(recipes[prefix + "recipe.json"]) and item["blender"] == BLENDER
        assert item["triangles"] == row["capture"]["game"]["triangles"]
        audit = json.loads(scenes[prefix + "audit.json"])
        assert (
            audit["passed"]
            and not audit["errors"]
            and not audit["review"]
            and audit["body"]["components"] == 1
        )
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
    assert viewer(scenes["Jewel/model.glb"]) == VIEWER.read_bytes()
    print("Verified all native scenes, source art, recipes, GLBs, validator and reimport evidence")


def gallery(study):
    from style_gallery import scores

    html = REVIEW.read_text(encoding="utf-8")
    template = Path(__file__).with_name("style_gallery.html").read_text(encoding="utf-8")
    start, tail = template.split("__PORTRAITS__")
    assert html.startswith(start) and html.endswith(tail) and "default-src 'none'" in html
    data = json.loads(html[len(start) : -len(tail)])
    items = data["people"]
    assert set(data["looks"]) == {"cel", "wash", "jewel", "ink"}
    assert set(data["extra"]) == {"Sora", "Mio"}
    images = [*data["looks"].values(), *data["extra"].values()]
    assert tuple(items) == SUBJECTS
    for name, person in items.items():
        expected = {"art.front", "art.turn"}
        for phase, results in study["subjects"][name]["variants"].items():
            expected.update(phase + "." + k for k in results["capture"]["frames"])
            assert scores(results) == person["scores"][phase]
        assert person["roles"] == study["subjects"][name]["roles"]
        assert set(person["images"]) == expected
        images.extend(person["images"].values())
    for image in images:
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
