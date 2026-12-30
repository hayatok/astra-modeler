# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline release checks for Astra 0.14.0. Requires only the Python standard library."""

import base64
import hashlib
import json
import re
import statistics
import struct
import zipfile
from pathlib import Path

import face_review
from face_judge import METHODS, SHA_PROTOCOL, SHA_RETEST, VIEWS, tally
from face_kit import BASE, CANDIDATES, DOC, EVIDENCE, EXT_OLD, GAME, LABELS, VIEWER
from face_kit import study as rebuild
from package import EXT, GODOT, ROOT, SKILL, SOURCE, VERSION, package
from release import COLLECTION, files, sums, verify_bundle
from style_kit import PORTRAITS, RECIPES, REVIEW, viewer
from style_report import ART, SUBJECTS, digest, read

HISTORY = ROOT / "results/v131"
CUTS = ROOT / "examples/cuts"
PREVIOUS = HISTORY / "study.json"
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
        CANDIDATES,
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
    for folder in (DOC, ART, EVIDENCE, EVIDENCE / "initial", CUTS):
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
    prefix = f"https://raw.githubusercontent.com/hayatok/astra-modeler/v{VERSION}/docs/v14/"
    for plate in ("front", "turn", "profile", "blink", "joy", "sections", "repairs"):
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
    for method, points in study["scores"]["headline"].items():
        part = f"| {LABELS[method]} | {points:.1f} |"
        assert part in results and part in notes, method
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


def retest(trial):
    first = EVIDENCE / "initial"
    deal = read(first / "deal.json")
    assert deal["protocol"] == SHA_PROTOCOL and deal["order"] == digest(first / "order.json")
    old = tally(read(first / "order.json"), read(first / "ballots.json"))
    assert old == read(first / "scores.json") and old["ranking"][0] == "shade"
    for path in (first / "candidates.zip", first / "differences.zip"):
        with zipfile.ZipFile(path) as z:
            archive_manifest(z)
    with zipfile.ZipFile(first / "differences.zip") as z:
        assert set(json.loads(z.read("rgba.json"))) == {
            f"{key}/{name}/{v}.png" for key in METHODS for name in SUBJECTS for v in VIEWS
        }
    before = read(first / "captures-control.json")
    changes = read(EVIDENCE / "correction.json")
    for name, row in before.items():
        control = trial["subjects"][name]["runs"]["control"]
        assert changes[name]["changed"] == {"Face.Head": ["keys"]}
        assert set(changes[name]["added"]) == {"Basis", "Joy"}
        assert changes[name]["pieces"] == row["pieces"] == control["pieces"]
        assert all(value == control["fields"][k] for k, value in row["fields"].items() if k != "keys")
        for k, frame in row["capture"]["frames"].items():
            assert control["capture"]["frames"][k]["camera"] == frame["camera"]
    a = read(first / "sections-control.json")
    assert a == read(first / "sections-shade.json")
    assert sum(any(e["exposed_skin"] for e in v.values()) for v in a.values()) == 5
    assert sum(e["exposed_skin"] for v in a.values() for e in v.values()) == 258
    for base in (first, EVIDENCE):
        sweep = read(base / "clearance.json")["subjects"]
        combo = read(base / "combo-form.json")["subjects"]
        assert set(sweep) == set(combo) == set(SUBJECTS)
        total = 0
        for name in SUBJECTS:
            for density in ("game", "studio"):
                samples = sweep[name][density]["levels"]
                assert [x["joy"] for x in samples] == [i / 20 for i in range(1, 21)]
                total += sum(x["crossings"] for x in samples)
                tests = combo[name][density]
                assert len(tests) == 12 and all(not r["errors"] for r in tests)
        assert total > 0 if base == first else total == 0
    print("Both rounds verified, including order seals, matched baseline correction and motion sweeps")


def evidence():
    trial = read(EVIDENCE / "study.json")
    assert trial == rebuild() and trial["version"] == VERSION
    decision = trial["winner"]
    deal = read(EVIDENCE / "deal.json")
    assert deal["protocol"] == SHA_PROTOCOL == digest(DOC / "protocol-ja.md")
    assert deal["retest"] == SHA_RETEST == digest(DOC / "retest-ja.md")
    assert deal["order"] == digest(EVIDENCE / "order.json")
    assert set(deal["cards"]) == set(read(EVIDENCE / "ballots.json"))
    for key, checksum in trial["sources"][decision].items():
        if key not in ("blender_manifest.toml", "ATELIER-ja.md"):
            assert digest(SOURCE / key) == checksum, key
    with zipfile.ZipFile(CANDIDATES) as z:
        archive_manifest(z)
    assert trial["scores"]["ranking"][0] == decision
    assert set(trial["subjects"]) == set(SUBJECTS)
    assert read(EVIDENCE / "gltf.json") == read(EVIDENCE / f"gltf-{decision}.json")
    for method in METHODS:
        validation = read(EVIDENCE / f"gltf-{method}.json")["subjects"]
        assert set(validation) == set(SUBJECTS)
        with zipfile.ZipFile(EVIDENCE / f"frames-{method}.zip") as z:
            frames = archive_manifest(z)
        assert len(frames) == 30
        for name, case in trial["subjects"].items():
            row = case["runs"][method]
            control = case["runs"]["control"]
            record = row["capture"]
            base = control["capture"]
            assert record["source"] == case["image"] == digest(ART / (name + ".png"))
            assert record["baseline"] == digest(BASE)
            assert record["blender"] == BLENDER
            assert record["render_samples"] == 6 and record["percent"] == 100
            assert record["camera"] == base["camera"] and record["plan"] == base["plan"]
            for k in ("hair.json", "distance.json", "recipe"):
                assert row[k] == control[k]
            assert set(record["frames"]) == set(VIEWS)
            for view in VIEWS:
                frame = record["frames"][view]
                assert frame["camera"] == base["frames"][view]["camera"]
                assert (
                    frame["camera"]["yaw"] == dict(front=0, turn=35, profile=62, blink=-18, joy=-26)[view]
                )
                img = frames[f"{name}/{view}.png"]
                assert sha(img) == frame["sha256"] and struct.unpack_from(">II", img, 16) == (887, 887)
            proof = validation[name]
            assert row["model.glb"] == proof["sha256"] and record["game"]["triangles"] == proof["triangles"]
            assert not proof["numErrors"] and not proof["numWarnings"]
            changed = row["changed"]
            if method == "shade":
                assert all(d == control["fields"][k] for k, d in row["fields"].items() if k != "colors")
                assert changed["colors"] and all(key.startswith("Face.") for key in changed["colors"])
                assert not any(v for k, v in changed.items() if k != "colors")
            if method == "form":
                assert "Face.Head" in changed["mesh"] and "Face.Head" in changed["keys"]
                assert {"Face.Lip.Tongue", "Face.Lip.Enamel"} <= set(changed["extra"])
                assert not changed["transform"]
                assert all(
                    k.startswith("Face.") for k in changed["mesh"] + changed["keys"] + changed["extra"]
                )
            if method == "control":
                assert not any(changed.values())
        del frames
    control = read(EVIDENCE / "sections-control.json")
    assert control == read(EVIDENCE / "sections-shade.json")
    for variant in ("control", "form"):
        eyes = read(EVIDENCE / f"eyes-{variant}.json")
        assert eyes["blender"] == BLENDER
        checks = eyes["results"]
        assert len(checks) == 6 and {row["model"] for row in checks} == set(SUBJECTS)
        for row in checks:
            samples = row["measurements"]
            assert len(samples) == 48 and all(x["passed"] and not x["self_hits"] for x in samples)
            for shot in samples:
                if shot["blink"] == 1:
                    assert not any(shot["visible"].values()) and not any(shot["sides"].values())
        sections = read(EVIDENCE / f"sections-{variant}.json")
        assert set(sections) == set(SUBJECTS)
        for row in sections.values():
            assert set(row) == {"base", "half", "slight", "full", "joy", "concern", "rest", "resolve"}
            assert all(
                not entry["invalid"] and 0 <= entry["exposed_skin"] <= entry["samples"]
                for entry in row.values()
            )
            assert row["joy"]["samples"] > 1000
            assert not any(shot["exposed_skin"] for shot in row.values())
    print(
        "Checked selection, registered protocol, code, 18 assets, 90 frames and rig diagnostics", decision
    )
    return trial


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
    report = read(HISTORY / "widths.json")
    assert report["archive"] == digest(BASE) and report["blender"] == BLENDER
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
    report = read(HISTORY / "taper.json")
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
    legacy = read(PREVIOUS)
    taper(legacy)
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
    sections = read(HISTORY / "sections.json")
    assert sections["blender"] == BLENDER and set(sections["subjects"]) == set(SUBJECTS)
    turns = read(HISTORY / "temples.json")
    assert turns["blender"] == BLENDER and turns["sections_per_quality"] == 8
    cases = turns["cases"]
    assert len(cases) == 100 and all(not (r["game"] or r["studio"]) for r in cases)
    assert len({(r["width"], r["volume"], r["style"], r["part"], r["whorl"]) for r in cases}) == 100
    test = read(EVIDENCE / "recipes.json")
    assert test["addon"] == digest(EXT) and test["archive"] == digest(RECIPES)
    assert recipes["adjustments.json"] == (CUTS / "adjustments.json").read_bytes()
    with zipfile.ZipFile(BASE) as baseline:
        for name in SUBJECTS:
            row = study["subjects"][name]["runs"][study["winner"]]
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
                == legacy["subjects"][name]["runs"]["initial"]["recipe"]
            )
            changes = legacy["subjects"][name]["adjustments"]["after_fit"]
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
    raw = json.loads(html.split(face_review.OPEN, 1)[1].split("</script>", 1)[0])
    assert face_review.page(raw) == REVIEW.read_bytes()
    items = raw.pop("images")
    assert raw == face_review.data(study) and set(items) == set(SUBJECTS)
    for item in items.values():
        assert set(item) == {"art", *METHODS}
        for key, shots in item.items():
            assert set(shots) == ({"front", "turn"} if key == "art" else set(VIEWS))
            for entry in shots.values():
                sources = [entry] if key == "art" else entry
                assert isinstance(sources, list) and 1 <= len(sources) <= 2
                for content in sources:
                    mime, encoded = content.split(",", 1)
                    assert mime == "data:image/webp;base64"
                    webp = base64.b64decode(encoded, validate=True)
                    assert (
                        webp[:4] == b"RIFF"
                        and webp[8:12] == b"WEBP"
                        and len(webp) == int.from_bytes(webp[4:8], "little") + 8
                    )
    print("Verified offline comparison, 180 frames and 12 reference views")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Do not skip assertions")
    check_hashes()
    for archive in (EXT, SKILL, GODOT):
        package(archive, validate=True)
    study = evidence()
    retest(study)
    models(study)
    gallery(study)
    documentation(study)
    print("RELEASE PASS", VERSION)
