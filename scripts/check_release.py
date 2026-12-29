# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the Atelier archives and recount the published measurements offline."""

import gzip
import hashlib
import json
import math
import re
import statistics
import xml.etree.ElementTree as ET
import zipfile

from atelier_evidence import EXPECTED, clip_sources, engine, metrics, playback
from atelier_examples import INPUTS, NAMES
from atelier_extras import inspect as separate_studies
from atelier_kit import verify_kohaku
from atelier_masks import verify
from atelier_report import digest, read, summary, verify_renderer, verify_study
from package import DIST, EXT, GODOT, ROOT, SKILL, VERSION, package
from release import COLLECTION, files, verify_bundle

RESULT = ROOT / "results/v10"


def check_hashes():
    index = (ROOT / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines()
    seen = set()
    for row in index:
        expected, name = row.split("  ", 1)
        path = ROOT / name
        assert name not in seen and not path.is_symlink() and path.resolve().is_relative_to(ROOT), name
        assert digest(path) == expected, name
        seen.add(name)
    assert {
        "README.md",
        "README-ja.md",
        "codex/SKILL.md",
        "dist/" + EXT.name,
        "dist/" + SKILL.name,
        "dist/" + GODOT.name,
        "integrations/godot/README-ja.md",
        "dist/astra_modeler-0.9.0.zip",
        "dist/astra-modeler-codex-0.9.0.zip",
        "docs/v10/start.html",
        "docs/v10/characters.jpg",
        "docs/v10/movement.jpg",
        "docs/v10/bends.jpg",
        "docs/v10/clay.jpg",
        "docs/v10/looks.jpg",
        "docs/v10/design.jpg",
        "examples/atelier/rei/base.json",
        "examples/atelier/rei/colour.json",
        "examples/atelier/rei/look.json",
        "examples/atelier/rei/frame.json",
        "examples/atelier/rei/look-frame.json",
        "examples/atelier/rei/shadows.svg",
        "examples/atelier/rei/soft.svg",
        "docs/v10/shadow.jpg",
        "results/v10/looks.json",
        "results/v10/capture-inputs.zip",
        "results/v10/supplement.json",
        "tests/atelier/clay.py",
        "tests/atelier/portable.py",
        "tests/atelier/recipes.py",
        "results/v10/recipes.json",
        "results/v10/clay-Nagi.json",
        "results/v10/clay-Rei.json",
        "docs/v10/fringe.jpg",
        "docs/v10/godot.jpg",
        "docs/v10/kit-ja.md",
        "docs/v10/recipes-ja.md",
        "docs/v10/kohaku-ja.md",
        "docs/v10/kohaku.jpg",
        "docs/v10/sora.jpg",
        f"dist/Astra-{VERSION}-Recipes.zip",
        f"dist/Astra-{VERSION}-Kohaku-ja.html",
        f"dist/Astra-{VERSION}-Kohaku.zip",
        "scripts/atelier_colour.py",
        "examples/atelier/challenge/flight.svg",
        "docs/v10/paint.jpg",
        "docs/v10/playback.jpg",
        "docs/v10/density.jpg",
        "docs/v10/blender-ja.md",
        "docs/v10/codex-ja.md",
        "docs/v10/primary.png",
        "docs/v10/layers.png",
        "docs/v10/hook.png",
        "docs/v10/wave.png",
        "results/v10/colour.json",
        "results/v10/playback.json",
        "results/v10/extra-masks.zip",
        "results/v10/revision.json",
        "results/v10/kohaku.json",
        "scripts/atelier_sora.py",
        "scripts/atelier_challenge.py",
        "scripts/atelier_extras.py",
        "examples/atelier/challenge/protocol.md",
        f"dist/Astra-{VERSION}-Review-ja.html",
        "docs/v10/results-ja.md",
        "docs/v10/testing-ja.md",
        "docs/v10/release-ja.md",
        "results/v10/validation.json",
        "results/v10/study.json",
        "results/v10/geometry.json.gz",
        "results/v10/masks.zip",
        "astra_modeler/ATELIER-ja.md",
        "scripts/check_release.py",
    } <= seen
    print("File hashes", len(index))


def check_documentation():
    notes = (ROOT / "docs/v10/release-ja.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| ([A-Za-z0-9][A-Za-z0-9._-]*) \|", notes, re.MULTILINE)
    assert sorted(rows) == sorted([*files(), "SHA256SUMS.txt"])
    start = files()[f"Astra-{VERSION}-Start-ja.html"].decode("utf-8")
    links = {link for link in re.findall(r'<a href="([^"]+)"', start) if not link.startswith("#")}
    assert links == set(rows) - {f"Astra-{VERSION}-Start-ja.html", COLLECTION}
    for name in rows:
        assert f"](https://github.com/hayatok/astra-modeler/releases/download/v{VERSION}/{name})" in notes
    verify_bundle(files())
    report = files()["results-ja.md"].decode("utf-8")
    resources = re.findall(r"\[[^\]]+\]\(([^\s)]+)\)", report)
    assert resources and all(href.startswith("https://") for href in resources)
    assert (
        f"https://raw.githubusercontent.com/hayatok/astra-modeler/v{VERSION}/docs/v10/playback.jpg"
        in resources
    )
    pages = [
        ROOT / "README.md",
        ROOT / "README-ja.md",
        ROOT / "astra_modeler/ATELIER-ja.md",
        ROOT / "codex/SKILL.md",
        ROOT / "integrations/godot/README-ja.md",
        *(ROOT / "docs/v10").glob("*.md"),
    ]
    for page in pages:
        for link in re.findall(r"\[[^\]]+\]\(([^\s)]+)\)", page.read_text(encoding="utf-8")):
            target = link.partition("#")[0]
            if not target or target.startswith("https://"):
                continue
            path = (page.parent / target).resolve()
            assert path.is_relative_to(ROOT) and path.exists(), (page, target)
    print("Checked release notes, start guide and links", len(pages), "pages")


def archives(validation):
    sample = DIST / f"Astra-{VERSION}-Kohaku.zip"
    verify_kohaku(sample)
    with zipfile.ZipFile(sample) as linked:
        for tag in ("colour", "kohaku"):
            file = "colour.json" if tag == "colour" else "evidence.json"
            assert json.loads(linked.read(file)) == read(RESULT / f"{tag}.json")
    for package_path in (EXT, SKILL, GODOT):
        package(package_path, validate=True)
        with zipfile.ZipFile(package_path) as z:
            assert len(z.infolist()) == validation["zip_members"][package_path.name]
    assert validation["assets_sha256"] == {
        name: hashlib.sha256(blob).hexdigest() for name, blob in files().items()
    }
    old = read(ROOT / "results/v9/validation.json")
    for filename, count in old["zip_members"].items():
        path = DIST / filename
        with zipfile.ZipFile(path) as z:
            assert len(z.infolist()) == count
        assert digest(path) == old["assets_sha256"][filename]


def portrait(result):
    a, b = result["before"], result["after"]
    for key in ("camera", "registration", "holdout", "fit", "crop"):
        assert a[key] == b[key]
    assert not set(a["fit"]).intersection(a["holdout"])
    assert set(a["holdout"]) == {"pupil.R", "pupil.L"}
    for item in (a, b):
        for label, field in (("holdout", "holdout_rms_px"), ("fit", "rms_px")):
            measured = math.sqrt(statistics.fmean(item["per_mark"][key] ** 2 for key in item[label]))
            assert math.isclose(measured, item[field], abs_tol=1e-10)


def published_tables(study):
    """Check the numbers people read, including the two views with lower agreement."""
    text = (ROOT / "docs/v10/results-ja.md").read_text(encoding="utf-8")
    notes = (ROOT / "docs/v10/release-ja.md").read_text(encoding="utf-8")
    names = {"Nagi": "ナギ", "Rei": "レイ", "Yura": "ユラ", "Sora": "ソラ", "Mei": "メイ"}
    mean = statistics.fmean
    rows = study["characters"]
    sides, pupils, fitted = [], [], []
    for key, item in rows.items():
        name, out = names[key], item["export"]
        total = sum(item["clumps"].values())
        assert f"| {name} | {total} | {out['triangles']:,} | {out['joints']} |" in text
        if "shape" not in item:
            continue
        pairs = [
            [100 * item["shape"][step][angle]["iou"] for step in ("v09", "model")]
            for angle in ("front", "side", "back")
        ]
        sides.extend(pairs)
        averages = [mean(c) for c in zip(*pairs, strict=True)]
        cells = " | ".join(f"{a:.2f} → {b:.2f}" for a, b in [*pairs, averages])
        assert f"| {name} | {cells} |" in text
        portrait = item["portrait"]
        a, b = portrait["before"], portrait["after"]
        fit = (a["rms_px"], b["rms_px"])
        gaze = (a["holdout_rms_px"], b["holdout_rms_px"])
        fitted.append(fit)
        pupils.append(gaze)
        assert f"| {name} | {fit[0]:.2f} → {fit[1]:.2f} | {gaze[0]:.2f} → {gaze[1]:.2f} |" in text
    for group in (fitted, pupils):
        first, last = (mean(c) for c in zip(*group, strict=True))
        assert f"**{first:.2f} → {last:.2f}**" in text
    yura = rows["Yura"]["shape"]
    start, selected = (100 * mean(view["iou"] for view in yura[p].values()) for p in ("initial", "model"))
    assert f"**{start:.2f}% → {selected:.2f}%**" in text
    old, new = (mean(c) for c in zip(*sides, strict=True))
    assert f"**{old:.2f} → {new:.2f}**" in text
    assert f"**{old:.2f}% → {new:.2f}%**" in notes
    assert f"{len(sides)}組中{sum(a < b for a, b in sides)}組で上昇" in text
    print("Checked silhouette, portrait and GLB tables against the study")


def compare_looks(after):
    """Keep the colour-only example separate from manual facial and hair edits."""
    base = INPUTS / "rei"
    report = read(RESULT / "looks.json")
    expected = {"base", "colour", "look"}
    rows = report["examples"]
    assert set(rows) == expected
    source = read(base / "frame.json")
    manual = read(base / "look-frame.json")
    assert manual["portrait"]["gaze"] == rows["look"]["gaze"] != after["gaze"]
    manual["portrait"]["gaze"] = after["gaze"]
    assert manual == source
    assert len({row["frame"] for row in rows.values()}) == 3
    recipes = {}
    for key, row in rows.items():
        path = base / (key + ".json")
        assert digest(path) == row["recipe"]
        recipes[key] = read(path)
        assert row["registration"] == after["registration"]
        assert set(row["per_mark"]) == set(after["per_mark"])
        if key in {"base", "colour"}:
            for field in ("gaze", "rms_px", "holdout_rms_px", "per_mark"):
                assert row[field] == after[field]
        for field, metric in (("fit", "rms_px"), ("holdout", "holdout_rms_px")):
            recomputed = math.sqrt(statistics.fmean(row["per_mark"][name] ** 2 for name in after[field]))
            assert math.isclose(recomputed, row[metric], abs_tol=1e-10)
        assert row["edits"] == len(recipes[key]["locks"])
    reference, colour, look = (recipes[key] for key in ("base", "colour", "look"))
    assert {k for k, v in colour.items() if v != reference.get(k)} == {"palette", "light"}
    assert {**colour, "palette": reference["palette"], "light": reference["light"]} == reference
    for k in ("body", "outfit", "hair"):
        assert reference[k] == look[k]
    assert len(look["locks"]) == 10 and len(look["paint"]) == 6
    strokes = ET.parse(base / "shadows.svg").getroot()
    assert [el.attrib for el in strokes.findall("{http://www.w3.org/2000/svg}path")] == look["paint"]
    soft = ET.parse(base / "soft.svg").getroot()
    updates = [el.attrib for el in soft.findall("{http://www.w3.org/2000/svg}path")]
    edits = [(a, b) for a, b in zip(look["paint"], updates, strict=True) if a != b]
    (pair,) = edits
    assert pair[0]["id"] == pair[1]["id"] == "bridge"
    assert float(pair[0]["fill-opacity"]) > float(pair[1]["fill-opacity"])
    views = {"front", "portrait", "quarter", "profile"}
    views.update(f"{v}-aligned" for v in ("front", "side", "back", "closeup"))
    assert set(report["pairs"]) == views
    for pair in report["pairs"].values():
        assert pair["alpha_changed"] == 0
        assert 0 < pair["visible_rgb_changed"] <= pair["height"] * pair["width"]
    closeup = report["pairs"]["closeup-aligned"]
    assert [closeup["width"], closeup["height"]] == after["crop"][2:]
    assert closeup["visible_rgb_changed"] == 195934
    print("Verified colour and expression variants", len(views), "image pairs")


def compare_sculpture(name, row):
    """Match the neutral render witnesses to both actual dressed character files."""
    record = read(RESULT / f"clay-{name}.json")
    assert record["light"] == "clay_studio.exr"
    assert record["pixels"] >= 1200
    assert record["blender"] == row["matched"]["blender"]
    assert record["legacy"]["source"] == row["matched"]["old_source"]
    assert record["model"]["source"] == row["hashes"]["model.blend"]
    shots = ("turn", "side", "shoulder", "knees")
    for mode, modifier in (("legacy", "Astra • Ink"), ("model", "Atelier • Line")):
        figure = record[mode]
        assert figure["crown"] > figure["floor"]
        assert 0 < figure["excluded"][modifier] <= figure["parts"]
        assert set(figure["frames"]) == set(shots)
    for frame, yaw in zip(shots, (24, 90, -22, 38), strict=True):
        a, b = (record[phase]["frames"][frame] for phase in ("legacy", "model"))
        assert a["yaw"] == b["yaw"] == yaw
        assert all(a[k] == b[k] for k in ("top", "bottom", "aspect"))
        assert a["sha256"] != b["sha256"]


def check_fringe(row):
    test = row["fringe_trial"]
    assert test["changed"] == ["Center", "TipCenter"]
    assert test["before"]["recipe"] != test["after"]["recipe"]
    assert set(test["views"]) == {"face", "quarter", "reverse", "profile", "opposite"}
    for name, view in test["views"].items():
        assert view["projection"]
        if name in ("face", "reverse"):
            assert view["before"] != view["after"]
    a, b = (test[key]["eyes"] for key in ("before", "after"))
    for yaw in ("-35", "0", "35"):
        for side in ("L", "R"):
            left, right = a[yaw][side], b[yaw][side]
            assert left["samples"] == right["samples"] and left["fraction"] >= right["fraction"]
            for eye in (left, right):
                assert round(sum(eye["by_piece"].values()) / eye["samples"], 4) == eye["fraction"]
    assert (a["-35"]["R"]["fraction"], b["-35"]["R"]["fraction"]) == (0.3587, 0.0179)


def figures(study, validation):
    assert study["study"]["version"] == VERSION
    verify_study(study["study"]["skill"])
    extra = read(RESULT / "supplement.json")
    verify_renderer(SKILL, extra["skill"])
    supplemental = extra["characters"]
    assert study["legacy_sha256"] == digest(DIST / "astra_modeler-0.9.0.zip")
    assert study["masks_sha256"] == digest(RESULT / "masks.zip")
    rows = study["characters"]
    assert set(rows) == set(NAMES) == set(validation["game"]) == set(validation["reimport_error_m"])
    guides = {}
    for name, row in rows.items():
        path = name.lower()
        assert row["initial_recipe"] == digest(INPUTS / (path + ".json"))
        assert row["body"]["components"] == 1
        assert not row["body"]["bad_edges"] and not row["body"]["bad_vertices"]
        assert sum(row["clumps"].values()) > 0
        if name != "Mei":
            assert row["image_sha256"] == digest(INPUTS / (name + ".png"))
            guide = INPUTS / (path + "-guide.json")
            guides[name] = read(guide)
            assert row["guide_sha256"] == digest(guide)
            guide_bytes = (INPUTS / (path + "-portrait.json")).read_bytes()
            # The frozen drawings had a trailing blank line, removed during packaging.
            if study["study"]["skill"] == digest(INPUTS / "challenge/frozen" / SKILL.name):
                guide_bytes += b"\n"
            assert row["portrait_sha256"] == hashlib.sha256(guide_bytes).hexdigest()
            portrait(row["portrait"])
            expected = {"unfitted", "marks", "model", "v09"}
            assert row["initial_legacy_recipe"] == digest(INPUTS / (path + "-v09.json"))
            if name in ("Nagi", "Rei"):
                compare_sculpture(name, supplemental[name])
            if name == "Yura":
                expected.add("initial")
                check_fringe(supplemental[name])
                assert row["svg"] == {k: digest(INPUTS / k) for k in ("moon.svg", "yura-locks.svg")}
                assert set(row["posts"].values()) == {8}
            assert set(row["shape"]) == expected
        else:
            assert "shape" not in row
        export = row["export"]
        game = validation["game"][name]
        assert game["sha256"] == row["hashes"]["model.glb"]
        assert not game["issues"]["messages"] and not game["issues"]["truncated"]
        features = game["features"]
        assert features["totalTriangleCount"] == row["triangles"] == export["triangles"]
        assert features["totalVertexCount"] == export["vertices"]
        assert features["hasSkins"] and features["hasMorphTargets"] and features["hasTextures"]
        assert features["animationCount"] == 1 and features["maxInfluences"] <= 4
        assert features["drawCallCount"] == 1 and not export["skipped"] and len(export["targets"]) == 7
        frames = validation["reimport_error_m"][name]
        assert set(frames) == {"0", "105", "129", "246"} and 0 <= max(frames.values()) < 0.00008
    compare_looks(supplemental["Rei"]["portrait"]["after"])
    verify(RESULT / "masks.zip", rows, guides)
    means = summary(rows)
    for group, entries in means.items():
        for phase, views in entries.items():
            expected = study["mean_iou"][group][phase]
            for view, score in views.items():
                assert math.isclose(score, expected[view], abs_tol=1e-12)
    print("Verified comparison", len(rows), "characters")


def installed_examples(study):
    archive = DIST / f"Astra-{VERSION}-Recipes.zip"
    tests = read(RESULT / "recipes.json")
    verify_renderer(EXT, tests["addon"])
    assert tests["archive"] == digest(archive)
    info = tests["examples"]
    assert len(info) == 8
    alt = read(RESULT / "revision.json")
    kohaku = read(RESULT / "kohaku.json")["stages"]["model"]
    with zipfile.ZipFile(archive) as z:
        assert set(info) == {k for k in z.namelist() if k.endswith(".json")}
        for file, result in info.items():
            recipe = z.read(file)
            assert result["recipe"] == hashlib.sha256(recipe).hexdigest()
            assert result["blender"] == "4.5.10 LTS"
            assert result["poses"] == ["current", "stand", "present", "wave", "bend"]
            assert result["paint"] == len(json.loads(recipe).get("paint", []))
            if file.startswith("Kohaku"):
                plan, counts = kohaku["plan"], kohaku["counts"]
                assert result["joints"] == kohaku["bones"]
                assert result["triangles"] == kohaku["triangles"]
            else:
                if file == "Sora-Finish.json":
                    subject = alt
                else:
                    subject = study["characters"][file[:-5]]
                    assert result["joints"] == subject["export"]["joints"]
                    assert result["triangles"] == subject["export"]["triangles"]
                plan, counts = subject["design_id"], subject["clumps"]
            assert result["plan"] == plan
            assert result["clumps"] == [
                counts["primary"],
                counts["primary"] + counts["secondary"],
                sum(counts.values()),
            ]
    print("Checked installed extension reports for", len(info), "recipes")


def validation_results(validation):
    assert validation["version"] == VERSION
    assert validation["study_sha256"] == digest(RESULT / "study.json")
    assert validation["geometry_sha256"] == digest(RESULT / "geometry.json.gz")
    tested = validation["platforms"]
    assert set(tested) == {"4.3.2", "4.5.10", "5.0.1", "5.2.0"}
    assert all(entry["checks"] == list(EXPECTED) for entry in tested.values())
    with gzip.open(RESULT / "geometry.json.gz", "rt", encoding="utf-8") as f:
        archive = json.load(f)
    clip_sources(archive, validation["game"])
    models = read(RESULT / "study.json")["characters"]
    for name, entry in archive["bends"]["characters"].items():
        assert entry["source"] == models[name]["hashes"]["model.blend"]
    engine(validation["godot"], validation["game"])
    results = metrics(archive)
    assert results == validation["checks"]
    print("Geometry and animation checks", VERSION)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Do not skip assertions")
    check_hashes()
    check_documentation()
    record = read(RESULT / "validation.json")
    archives(record)
    replay = read(RESULT / "playback.json")
    assert playback(replay, read(RESULT / "colour.json")) == replay["checks"]
    print("Verified game playback for the published Kohaku sample")
    validation_results(record)
    study = read(RESULT / "study.json")
    figures(study, record)
    published_tables(study)
    installed_examples(study)
    separate_studies()
    print("RELEASE PASS", VERSION)
