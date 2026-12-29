# SPDX-License-Identifier: GPL-3.0-or-later
"""Summarise the geometry, animation and distribution tests with standard Python."""

import argparse
import gzip
import hashlib
import json
import re
import statistics
import zipfile
from pathlib import Path

from atelier_examples import NAMES
from atelier_report import digest, read, verify_renderer, verify_study
from package import EXT, GODOT, ROOT, SKILL, VERSION
from release import files

CASES = ("body", "matrix", "forecast", "fringes", "feet", "eyes", "framing", "sweep", "bends")
POSTURES = ("stand", "present", "wave", "bend")
JOINTS = ("Elbow.L", "Elbow.R", "Knee.L", "Knee.R")
EXPECTED = (
    "INSTALL PASS",
    "PACKAGED AGENT PASS",
    "ATELIER CONTRACT PASS",
    "ATELIER OPERATORS PASS",
    "ATELIER GUARDS PASS",
    "ATELIER SUITE PASS",
    "ATELIER MARGIN PASS",
    "ATELIER OUTLINE PASS",
    "Passed orthographic camera, pose isolation, unobserved points and portrait fitting",
    "SVG PATHS PASS",
    "SVG UI PASS",
    "PAINT INPUT PASS",
    "BELT CATCH PASS 21",
    "SURFACE PAINT PASS",
    "ATELIER NATIVE RELOAD PASS",
    "ATELIER ROUNDTRIP PASS",
    "PLATFORM PASS",
)


def envelope(sections):
    assert sections and all(set(s) == set(JOINTS) for s in sections)
    result = {}
    for label in ("Elbow", "Knee"):
        values = [s[k] for s in sections for k in JOINTS if k.startswith(label)]
        assert 0.80 <= min(values) <= max(values) <= 1.25
        result[label] = {"min": min(values), "max": max(values)}
    return result


def body(trials):
    assert trials["skinning"] == "linear" and tuple(trials["poses"]) == POSTURES
    rows = trials["results"]
    assert [r["i"] for r in rows] == list(range(300))
    assert not any(row["issues"] for row in rows)
    sections = [row["section_area_ratio"][tag] for row in rows for tag in POSTURES]
    return dict(cases=len(rows), poses=len(sections), issues=0, section_area_ratio=envelope(sections))


def matrix(trials):
    rows = trials["results"]
    assert [r["index"] for r in rows] == list(range(112))
    checks, review = [], {}
    for row in rows:
        assert row["passed"] and not row["errors"]
        if row["review"]:
            review[str(row["index"])] = row["review"]
        assert not row["missing_pieces"] and row["rig"]["max_influences"] <= 4
        assert row["body"]["components"] == 1
        for tag in POSTURES:
            pose = row["poses"][tag]
            assert not pose["body_self_pairs"]
            checks.append(pose["section_area_ratio"])
    return dict(
        cases=len(rows), poses=len(checks), errors=0, review=review, section_area_ratio=envelope(checks)
    )


def forecasts(trials, difficult=False):
    rows = trials["results"]
    before, after = ("before", "after") if difficult else ("original", "option")
    assert [r["index"] for r in rows] == list(range(36 if difficult else 112))
    errors = []
    for row in rows:
        assert len(row[before]) == len(row["forecast"]) == 6
        errors.extend(abs(a - b) for a, b in zip(row[before], row["forecast"], strict=True))
    proposed = [r for r in rows if after in r]
    for r in proposed:
        assert len(r[after]) == 6 and sum(r[after]) < sum(r[before])
        assert not r.get("errors") and not r.get("review")
    assert max(errors) < 0.12 and statistics.fmean(errors) < 0.013
    if difficult:
        assert len(proposed) >= 24
    return dict(
        cases=len(rows),
        samples=len(errors),
        obstructed=sum(x > 0 for r in rows for x in r[before]),
        forecast_mae=statistics.fmean(errors),
        forecast_max_error=max(errors),
        proposals=len(proposed),
        lower_sum=sum(sum(r[after]) < sum(r[before]) for r in proposed),
        lower_peak=sum(max(r[after]) < max(r[before]) for r in proposed),
        mean_peak_before=statistics.fmean(max(r[before]) for r in proposed),
        mean_peak_after=statistics.fmean(max(r[after]) for r in proposed),
    )


def eyes(trials, names=NAMES):
    cases = trials["results"]
    assert len(cases) == len(names) and {r["model"] for r in cases} == set(names)
    states = {
        (g, m, b)
        for g in ("Center", "Look.L", "Look.R")
        for m in ("Rest", "Joy", "Concern", "Resolve")
        for b in (0, 0.5, 0.8, 1)
    }
    closed = 0
    for row in cases:
        records = row["measurements"]
        assert len(records) == len(states)
        assert {(r["gaze"], r["mood"], r["blink"]) for r in records} == states
        for r in records:
            assert r["passed"] and not r["self_hits"]
            assert set(r["sides"]) == {"-37", "37"} and len(r["visible"]) == 12
            if r["blink"] == 1:
                assert not any(r["visible"].values()) and not any(r["sides"].values())
                closed += 1
            elif r["blink"] == 0:
                assert all(r["visible"].values())
            else:
                assert all(v > 0 for k, v in r["visible"].items() if k.endswith(".Iris"))
    return dict(subjects=len(cases), states=len(states) * len(cases), closed=closed, issues=0)


def feet(trials, names=NAMES):
    cases = trials["studies"]
    assert len(cases) == len(names) and {r["name"] for r in cases} == set(names)
    for case in cases:
        assert [r["amount"] for r in case["results"]] == [0, 0.2, 0.4, 0.6, 0.8, 1]
    records = [r for case in cases for r in case["results"]]
    for r in records:
        assert not (r["self"] or r["zero"] or r["edges"] or r["pins"])
        assert 0 <= r["drift_mm"] < 0.02 and r["level_error"] < 0.00005
    return dict(
        states=len(records),
        max_drift_mm=max(r["drift_mm"] for r in records),
        section_area_ratio=envelope([r["joints"] for r in records]),
    )


def framing(trials, names=NAMES):
    cases = trials["subjects"]
    assert set(cases) == set(names)
    margins = []
    for subject in cases.values():
        assert set(subject) == set(POSTURES)
        for row in subject.values():
            assert set(row) == {"front", "turn", "other", "side", "back", "nape"}
            margins.extend(row.values())
    assert min(margins) > 0.01
    return dict(views=len(margins), min_margin=min(margins))


def sweep(trial, names=NAMES):
    assert trial["fps"] == 100 and set(trial["characters"]) == set(names)
    areas = []
    for case in trial["characters"].values():
        assert case["vertices"] > 2000 and not case["self_contacts"]
        assert case["extra_uv_vertices"] and 0 <= case["largest_seam_gap_m"] < 1e-5
        assert list(case["sections"]) == list(map(str, range(321)))
        areas.extend(case["sections"].values())
    return dict(
        models=len(names),
        frames=len(areas),
        body_self_contacts=0,
        fps=trial["fps"],
        section_area_ratio=envelope(areas),
        max_seam_gap_m=max(case["largest_seam_gap_m"] for case in trial["characters"].values()),
    )


def engine(data, game, names=NAMES):
    assert data["adapter_sha256"] == digest(GODOT)
    reports = data["renderers"]
    modes = {"forward_plus", "gl_compatibility"}
    assert set(reports) == modes | {"editor"} and set(data["swatches"]) == modes
    for method, row in reports.items():
        assert row["godot"].startswith("4.7.2-") and not row["failures"]
        assert row["renderer"] == ("headless" if method == "editor" else method)
        assert [c["name"] for c in row["checks"]] == list(names)
        for c in row["checks"]:
            assert c["imported_by_editor"] == (method == "editor")
            primary = game[c["name"]]
            assert c["glb_sha256"] == primary["sha256"]
            assert c["triangles"] == primary["features"]["totalTriangleCount"]
            assert c["vertices"] == primary["features"]["totalVertexCount"]
            assert c["joints"] >= 60
            clip = c["wave"]
            assert set(clip) == {"0", "105", "129", "246", "271", "320"}
            assert all(max(map(abs, clip[k])) < 0.0005 for k in ("0", "320"))
            assert all(clip[k][0] > 0.21 and clip[k][1] > 0.77 for k in ("105", "129", "246"))
            assert clip["271"][2] > 0.98
    for values in data["swatches"].values():
        assert len(values) == 5
        for actual, expected, err in values:
            pixels = zip(bytes.fromhex(actual), bytes.fromhex(expected), strict=True)
            assert len(actual) == 6 and max(abs(a - b) for a, b in pixels) == err <= 3


def clip_sources(archive, game):
    for name in NAMES:
        assert archive["sweep"]["characters"][name]["sha256"] == game[name]["sha256"]


def bends(data):
    models = data["characters"]
    assert set(models) == set(NAMES)
    report = {}
    for frame, label in (("wave", "Elbow.R"), ("bend", "Knee.L")):
        results = []
        for case in models.values():
            a, b = (case[mode][frame][label] for mode in ("control", "assisted"))
            assert 0 < a < b and 0.80 <= b <= 1.25
            results.append((a, b))
        report[label] = {
            mode: statistics.fmean(values)
            for mode, values in zip(("control", "assisted"), zip(*results), strict=True)
        }
    for case in models.values():
        assert set(case["png"]) == {
            pose + "-" + mode + ".png" for pose in ("wave", "bend") for mode in ("control", "assisted")
        }
    return dict(models=len(models), mean_area_ratio=report)


def metrics(archive):
    assert {trial["blender"] for trial in archive.values()} == {"4.5.10 LTS"}
    return dict(
        body=body(archive["body"]),
        matrix=matrix(archive["matrix"]),
        forecast=forecasts(archive["forecast"]),
        fringes=forecasts(archive["fringes"], difficult=True),
        feet=feet(archive["feet"]),
        eyes=eyes(archive["eyes"]),
        framing=framing(archive["framing"]),
        sweep=sweep(archive["sweep"]),
        bends=bends(archive["bends"]),
    )


def platform(path):
    contents = path.read_text(encoding="utf-8")
    for target in (EXT, SKILL):
        archived = re.search(re.escape(target.name) + r" files \d+ sha256 ([a-f0-9]{64})", contents)
        assert archived is not None
        verify_renderer(target, archived[1])
    for term in EXPECTED:
        assert term in contents, (term, path)
    version = re.search(r"^Blender (\d+\.\d+\.\d+)", contents, re.MULTILINE)[1]
    name = re.search(r"^PLATFORM PASS \S+ (.*)$", contents, re.MULTILINE)[1]
    return version, dict(os=name, checks=list(EXPECTED), log_sha256=digest(path))


def validate_game(sources, rows):
    info = {}
    for name in NAMES:
        report = read(sources / name / "model/model.glb.json")
        output = rows[name]["export"]
        assert report["sha256"] == rows[name]["hashes"]["model.glb"]
        assert not report["issues"]["messages"] and not report["issues"]["truncated"]
        assert report["info"]["totalVertexCount"] == output["vertices"]
        assert report["info"]["totalTriangleCount"] == output["triangles"]
        info[name] = dict(
            validator=report["validatorVersion"],
            sha256=report["sha256"],
            issues=report["issues"],
            features={
                key: report["info"][key]
                for key in (
                    "hasSkins",
                    "hasMorphTargets",
                    "hasTextures",
                    "drawCallCount",
                    "totalVertexCount",
                    "totalTriangleCount",
                    "maxInfluences",
                    "animationCount",
                )
            },
        )
    return info


def roundtrip(path, names=NAMES):
    log = path.read_text(encoding="utf-8")
    assert "ATELIER ROUNDTRIP PASS" in log
    frames = {}
    for name, data in re.findall(r"^ASSET (\S+) (.*)$", log, re.MULTILINE):
        assert name not in frames
        frames[name] = json.loads(data)
    assert set(frames) == set(names)
    for times in frames.values():
        assert set(times) == {"0", "105", "129", "246"} and max(times.values()) < 0.00008
    return frames


def playback(record, paint):
    """Recompute checks on the extra sample without changing the five-model study."""
    names = ("Kohaku",)
    assert record["model_sha256"] == paint["products"]["model.blend"]
    assert paint["streams"]["model"] == paint["streams"]["reopen"]
    for stage in ("model", "plain", "reopen"):
        glb = paint["streams"][stage]
        report = record["validator"][stage]
        assert report["sha256"] == glb["file"]
        issues = report["issues"]
        assert not issues["messages"] and not issues["truncated"]
        assert not any(issues[key] for key in ("numWarnings", "numErrors", "numInfos", "numHints"))
        features = report["info"]
        assert features["totalVertexCount"] == glb["vertices"]
        assert features["totalTriangleCount"] == glb["triangles"]
        assert features["hasSkins"] and features["hasTextures"] and features["hasMorphTargets"]
        assert features["animationCount"] == features["drawCallCount"] == 1
        assert features["maxInfluences"] <= 4
    target = record["validator"]["model"]
    game = {"Kohaku": dict(sha256=target["sha256"], features=target["info"])}
    engine(record["godot"], game, names)
    for renderer in record["godot"]["renderers"].values():
        assert renderer["checks"][0]["joints"] == paint["export"]["model"]["joints"]
    data = record["trials"]
    assert {row["blender"] for row in data.values()} == {"4.5.10 LTS"}
    assert data["sweep"]["characters"]["Kohaku"]["sha256"] == target["sha256"]
    errors = record["reimport_error_m"]["Kohaku"]
    assert set(errors) == {"0", "105", "129", "246"} and 0 <= max(errors.values()) < 0.00008
    return dict(
        feet=feet(data["feet"], names),
        eyes=eyes(data["eyes"], names),
        framing=framing(data["framing"], names),
        sweep=sweep(data["sweep"], names),
        max_reimport_error_m=max(errors.values()),
    )


def build_playback(inputs, study, destination):
    """Attach the painted character tests to the exact GLB and Blender sources."""
    data = {key: read(inputs / (key + ".json")) for key in ("eyes", "feet", "framing", "sweep")}
    ((folder, run),) = data["sweep"]["characters"].items()
    assert folder == study.resolve().name
    data["sweep"]["characters"] = {"Kohaku": run}
    record = dict(
        model_sha256=digest(study / "model/model.blend"),
        validator={key: read(study / key / "model.glb.json") for key in ("plain", "model", "reopen")},
        trials=data,
        godot=read(inputs / "godot.json"),
        reimport_error_m=roundtrip(inputs / "roundtrip.log", ("Kohaku",)),
    )
    record["checks"] = playback(record, read(destination / "colour.json"))
    print(json.dumps(record["checks"], indent=2))
    with (destination / "playback.json").open("x", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")


def build(inputs, study, destination):
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    result = read(destination / "study.json")
    verify_study(result["study"]["skill"])
    reports = {key: read(inputs / (key + ".json")) for key in CASES}
    checks = metrics(reports)
    for name, entry in reports["bends"]["characters"].items():
        assert entry["source"] == result["characters"][name]["hashes"]["model.blend"]
    glb = validate_game(study, result["characters"])
    clip_sources(reports, glb)
    rendered = read(inputs / "godot.json")
    engine(rendered, glb)
    reloads = roundtrip(inputs / "roundtrip.log")
    platforms = dict(platform(path) for path in inputs.glob("platform-*.log"))
    assert set(platforms) == {"4.3.2", "4.5.10", "5.0.1", "5.2.0"}
    print(json.dumps(checks, indent=2))
    raw = destination / "geometry.json.gz"
    if raw.exists() or (destination / "validation.json").exists():
        raise FileExistsError("Use a new directory for each experiment")
    blob = json.dumps(reports, separators=(",", ":"), allow_nan=False).encode("utf-8")
    raw.write_bytes(gzip.compress(blob, mtime=0))
    members = {}
    for path in (EXT, SKILL, GODOT):
        with zipfile.ZipFile(path) as z:
            members[path.name] = len(z.namelist())
    summary = dict(
        version=VERSION,
        assets_sha256={k: hashlib.sha256(b).hexdigest() for k, b in files().items()},
        zip_members=members,
        platforms=platforms,
        geometry_sha256=digest(raw),
        study_sha256=digest(destination / "study.json"),
        checks=checks,
        game=glb,
        godot=rendered,
        reimport_error_m=reloads,
    )
    with (destination / "validation.json").open("x", encoding="utf-8") as stream:
        json.dump(summary, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("inputs", type=Path)
    p.add_argument("study", type=Path)
    p.add_argument("destination", type=Path, default=ROOT / "results/v10", nargs="?")
    p.add_argument(
        "--kohaku", action="store_true", help="Save the separate painted character playback checks"
    )
    args = p.parse_args()
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    (build_playback if args.kohaku else build)(args.inputs, args.study, args.destination)
