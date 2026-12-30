# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline release checks for Astra 0.13.1. Requires only the Python standard library."""

import base64
import hashlib
import json
import re
import statistics
import struct
import zipfile
from pathlib import Path

from hair_kit import (
    ADDITIONAL,
    BASE,
    CUTS,
    EVIDENCE,
    EXT_OLD,
    FRAMES,
    GAME,
    PREVIOUS,
    VARIANTS,
    VIEWER,
    WIDE,
    means,
)
from package import EXT, GODOT, ROOT, SKILL, SOURCE, VERSION, package
from release import COLLECTION, files, sums, verify_bundle
from style_kit import PORTRAITS, RECIPES, REVIEW, viewer
from style_report import ART, SUBJECTS, digest, read

DOC = ROOT / "docs/v131"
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
        EXT_OLD,
        PREVIOUS,
        BASE,
        EXT,
        SKILL,
        GODOT,
        RECIPES,
        PORTRAITS,
        GAME,
        VIEWER,
        REVIEW,
    ]
    for folder in (DOC, ART, EVIDENCE, CUTS):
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
    prefix = f"https://raw.githubusercontent.com/hayatok/astra-modeler/v{VERSION}/docs/v131/"
    for plate in ("front", "turn", "wide", "back", "angles", "highlights", "refinement"):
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
        part = f"| {row['outline_px']:.2f} px | {row['front_head']:.4f} | {row['turn_head']:.4f} |"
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


def outline_metrics(a, b):
    assert len(a) == len(b) == 887
    assert all(0 <= left <= right < 887 for rows in (a, b) for left, right in rows[71:594])

    def widths(rows):
        return round(statistics.fmean(right - left + 1 for left, right in rows[89:177]), 3)

    distances = [[abs(x - y) for x, y in zip(q, t)] for q, t in zip(a[71:594], b[71:594])]
    both = sorted(v for pair in distances for v in pair)
    i = (len(both) - 1) * 9 / 10
    lo = int(i)
    return dict(
        mean_px=round(statistics.fmean(both), 3),
        left_px=round(statistics.fmean(q[0] for q in distances), 3),
        right_px=round(statistics.fmean(q[1] for q in distances), 3),
        p90_px=round(both[lo] + (i - lo) * (both[lo + 1] - both[lo]), 3),
        clipped=sum(left == 0 or right == 886 for left, right in a[71:594]),
        upper_width=widths(a),
        target_width=widths(b),
    )


def evidence():
    study = read(EVIDENCE / "study.json")
    bounds = read(EVIDENCE / "boundaries.json")
    assert study["version"] == VERSION and study["baseline_sha256"] == digest(EXT_OLD)
    assert study["recipe_pack_sha256"] == digest(BASE)
    assert study["baseline_study_sha256"] == digest(PREVIOUS)
    prior = read(PREVIOUS)
    assert study["means"] == means(study)
    assert tuple(study["subjects"]) == SUBJECTS
    assert set(study["features"]["samples"]) == set(SUBJECTS) == set(bounds)
    assert study["features"]["sha256"] == "83141175ec78b4ff9a2bb58a4c7c264ba0054d1c2e122e5a8114b79a8d4179ea"
    with zipfile.ZipFile(EVIDENCE / "frames.zip") as z:
        images = archive_manifest(z)
    assert len(images) == len(SUBJECTS) * len(FRAMES) * len(VARIANTS)
    for name, item in study["subjects"].items():
        runs = item["runs"]
        assert tuple(runs) == VARIANTS
        assert digest(ART / (name + ".png")) == item["image"]
        assert item["adjustments"] == read(CUTS / "adjustments.json")[name]
        old = runs["baseline"]["capture"]
        for version, row in runs.items():
            cap = row["capture"]
            assert cap["source"] == item["image"]
            if version == "baseline":
                archived = prior["subjects"][name]["runs"]["v13"]
                assert row["recipe"] == archived["recipe"]
                assert cap["frames"] == archived["capture"]["frames"]
                assert cap["plan"] == archived["capture"]["plan"]
                assert cap["baseline"] in (prior["recipe_pack_sha256"], digest(BASE))
            else:
                assert cap["baseline"] == digest(BASE)
            assert cap["blender"] == BLENDER and cap["render_samples"] == 6 and cap["percent"] == 100
            assert (
                cap["camera"] == old["camera"] == read(CUTS / (name + "-guide.json"))["portrait"]["camera"]
            )
            views = set(FRAMES)
            if version != "initial":
                views.update(WIDE)
                views.update(ADDITIONAL)
            assert set(cap["frames"]) == views
            for view, frame in cap["frames"].items():
                if view in old["frames"]:
                    assert frame["camera"] == old["frames"][view]["camera"]
                if view in FRAMES:
                    raw = images[f"{name}/{version}/{view}.png"]
                    assert sha(raw) == frame["sha256"]
                    assert raw[:8] == bytes.fromhex("89504e470d0a1a0a") and struct.unpack_from(
                        ">II", raw, 16
                    ) == (887, 887)
                    values = study["features"]["samples"][name][view][version]
                    assert set(values) == {"head", "inner"} and all(-1 <= s <= 1 for s in values.values())
            assert (
                outline_metrics(bounds[name][version], bounds[name]["reference"])
                == item["outline"][version]
            ), (name, version)
    print("Verified matched cameras, raw PNGs, outline errors and feature means")
    return study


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


def widths(recipes):
    report = read(EVIDENCE / "widths.json")
    assert report["archive"] == digest(RECIPES) and report["blender"] == BLENDER
    samples = report["subjects"]
    assert tuple(samples) == SUBJECTS
    for name, pair in samples.items():
        design = json.loads(recipes[name + "/hair.json"])
        free, guided = pair["free"], pair["guided"]
        assert guided["plan"] == design["plan_id"] != free["plan"]
        assert guided["rows"] == json.loads(recipes[name + "/distance.json"])["samples"]
        expected = [
            (t, side, target)
            for t, left, right in design["hair_outline"]
            for side, target in (("image_left", left), ("image_right", right))
        ]
        for condition in (free, guided):
            rows = condition["rows"]
            assert [(r["row"], r["side"], r["target"]) for r in rows] == expected
            assert all(abs(r["delta"] + r["target"] - r["radius"]) <= 0.001001 for r in rows)
            assert round(statistics.fmean(abs(r["delta"]) for r in rows), 4) == condition["mae"]
    for phase in ("free", "guided"):
        scores = (samples[n][phase]["mae"] for n in SUBJECTS)
        assert round(statistics.fmean(scores), 4) == report["means"][phase]
    print("Verified width-only comparison", report["means"])


def taper(study):
    report = read(EVIDENCE / "taper.json")
    assert report["blender"] == BLENDER
    mio = study["subjects"]["Mio"]["runs"]
    for name, version in (("baseline", "baseline"), ("current", "v131")):
        row = report[name]
        assert row["plan"] == mio[version]["capture"]["plan"]
        locks = row["locks"]
        assert len(locks) == 11 and {r["lock"] for r in locks} == {f"Veil{i}" for i in range(11)}
        values = [r["drop"] for r in locks]
        assert values == sorted(values, reverse=True)
        assert row["median"] == statistics.median(values) and row["worst"] == max(values)
        assert row["review"] == [r["lock"] for r in locks if r["drop"] >= 0.65]
        for item in locks:
            assert 71 <= item["row"] <= 95 and (item["row"] * 4).is_integer()
            assert item["before"] > 0 and item["after"] > 0
            ratio = 1 - item["after"] / item["before"]
            assert abs(item["drop"] - max(0.0, ratio)) < 0.00002
    print("Verified both sets of 11 section widths, drop ratios and diagnostic flags")


def models(study):
    validator = read(EVIDENCE / "gltf.json")["subjects"]
    checks = read(EVIDENCE / "roundtrip.json")
    assert checks["blender"] == BLENDER
    imported = {row["name"]: row for row in checks["subjects"]}
    assert set(validator) == set(imported) == set(SUBJECTS)
    with zipfile.ZipFile(RECIPES) as z:
        recipes = archive_manifest(z)
    widths(recipes)
    taper(study)
    with zipfile.ZipFile(PORTRAITS) as z:
        scenes = archive_manifest(z)
    assert scenes["README-ja.md"] == (DOC / "portraits-ja.md").read_bytes()
    assert recipes["README-ja.md"] == (DOC / "recipes-ja.md").read_bytes()
    assert len(scenes) == 1 + len(SUBJECTS) * 7 and len(recipes) == 2 + len(SUBJECTS) * 8
    with zipfile.ZipFile(GAME) as z:
        playable = archive_manifest(z)
    assert playable["README-ja.md"] == (DOC / "game-ja.md").read_bytes() and len(playable) == 1 + 2 * len(
        SUBJECTS
    )
    sections = read(EVIDENCE / "sections.json")
    assert sections["blender"] == BLENDER and set(sections["subjects"]) == set(SUBJECTS)
    turns = read(EVIDENCE / "temples.json")
    assert turns["blender"] == BLENDER and turns["sections_per_quality"] == 8
    cases = turns["cases"]
    assert len(cases) == 100 and all(not (r["game"] or r["studio"]) for r in cases)
    assert len({(r["width"], r["volume"], r["style"], r["part"], r["whorl"]) for r in cases}) == 100
    test = read(EVIDENCE / "recipes.json")
    assert test["addon"] == digest(EXT) and test["archive"] == digest(RECIPES)
    assert recipes["adjustments.json"] == (CUTS / "adjustments.json").read_bytes()
    with zipfile.ZipFile(BASE) as baseline:
        for name in SUBJECTS:
            row = study["subjects"][name]["runs"]["v131"]
            prefix = name + "/"
            previous = json.loads(baseline.read(prefix + "recipe.json"))
            cfg = json.loads(recipes[prefix + "recipe.json"])
            auto = json.loads(recipes[prefix + "initial.json"])
            assert json.loads(recipes[prefix + "guide.json"]) == json.loads(
                baseline.read(prefix + "guide.json")
            )
            assert json.loads(recipes[prefix + "guide.json"]) == read(CUTS / (name + "-guide.json"))
            assert recipes[prefix + "seed.json"] == (CUTS / (name + ".json")).read_bytes()
            assert recipes[prefix + name + ".png"] == (ART / (name + ".png")).read_bytes()
            assert cfg == previous
            assert auto == json.loads(baseline.read(prefix + "initial.json"))
            assert len(cfg["face"]) == 49 and not cfg["locks"] and not cfg["lock_style"]
            assert cfg["hair"]["construction"] == "contour"
            assert (
                sha(recipes[prefix + "initial.json"])
                == study["subjects"][name]["runs"]["initial"]["recipe"]
            )
            changes = study["subjects"][name]["adjustments"]["after_fit"]
            auto["hair"].update(changes)
            assert auto == cfg
            assert sha(recipes[prefix + "recipe.json"]) == row["recipe"]
            for key in ("recipe.json", "guide.json", "hair.json"):
                assert recipes[prefix + key] == scenes[prefix + key]
            fit = json.loads(recipes[prefix + "measurement.json"])
            assert (
                fit["hair_outline"] == cfg["hair_outline"]
                and fit["source_sha256"] == study["subjects"][name]["image"]
            )
            assert fit["camera"] == row["capture"]["camera"]
            outline = json.loads(recipes[prefix + "distance.json"])
            assert len(outline["samples"]) == 2 * len(fit["hair_outline"])
            plan = json.loads(recipes[prefix + "hair.json"])
            assert plan["plan_id"] == row["capture"]["plan"] and plan["hair_outline"] == cfg["hair_outline"]
            assert all(m["lock"] in plan["clumps"] for m in outline["largest"])
            assert sha(recipes[prefix + "distance.json"]) == row["distance.json"]
            for key in ("hair.blend", "hair.json", "audit.json"):
                assert sha(scenes[prefix + key]) == row[key]
            item = test["examples"][prefix + "recipe.json"]
            assert item["recipe"] == sha(recipes[prefix + "recipe.json"]) and item["blender"] == BLENDER
            assert item["triangles"] == row["capture"]["game"]["triangles"]
            audit = json.loads(scenes[prefix + "audit.json"])
            assert audit["passed"] and not audit["errors"] and not audit["review"]
            assert audit["body"]["components"] == 1 and not audit["unavailable_poses"]
            check = audit["poses"]["current"]
            assert not check["self_intersections"] and not check["degenerate_triangles"]
            assert not check["hair"]["exposed_roots"] and not check["hair"]["detached"]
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
            assert sha(scenes[prefix + "model.blend"]) == row["model.blend"] == geo["blend_sha256"]
            for quality in ("game", "studio"):
                item = sections["subjects"][name][quality]
                assert not item["overlap"] and item["locks"] == len(plan["clumps"])
                if quality == "game":
                    assert item["plan"] == plan["plan_id"]
            assert playable[prefix + "export.json"] == scenes[prefix + "export.json"]
            data = playable[prefix + "model.glb"]
            assert sha(data) == row["model.glb"] == report["sha256"] == geo["glb_sha256"]
            glb(data, game)
    assert viewer(playable["Mio/model.glb"], "ミオ・水彩") == VIEWER.read_bytes()
    print("Verified hair guides, models, source art, recipes, GLBs, validator and reimport evidence")


def gallery(study):
    html = REVIEW.read_text(encoding="utf-8")
    assert VERSION in html and "default-src 'none'" in html
    assert not re.search(r"<script[^>]+src=", html)
    body = html.split("const data=", 1)[1].split(";\nconst captions=", 1)[0]
    items = json.loads(body)
    assert tuple(items) == SUBJECTS
    for name, item in items.items():
        assert item["outline"] == study["subjects"][name]["outline"]
        expected = set(FRAMES + WIDE + ADDITIONAL)
        assert set(item["frames"]) == expected
        for view, shots in item["frames"].items():
            expected = {"v131"}
            if view in WIDE + ADDITIONAL:
                expected.add("baseline")
            if view in FRAMES:
                expected.update(("art", "initial", "baseline"))
            assert set(shots) == expected
            for data in shots.values():
                mime, payload = data.split(",", 1)
                assert mime == "data:image/jpeg;base64"
                raw = base64.b64decode(payload, validate=True)
                assert raw[:2] == bytes.fromhex("ffd8") and raw[-2:] == bytes.fromhex("ffd9")
    print("Verified gallery, eight views and measurement captions")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Do not skip assertions")
    check_hashes()
    for archive in (EXT, SKILL, GODOT):
        package(archive, validate=True)
    study = evidence()
    models(study)
    gallery(study)
    documentation(study)
    print("RELEASE PASS", VERSION)
