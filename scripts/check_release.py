# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline checks for the Reference Fit release and the archived v0.6 Lyra release. No Blender, API access or external packages required."""

import base64
import hashlib
import json
import sys
import zipfile
from collections import Counter

from check_fit import check_fit
from check_shape import check_shape
from check_turn import check_turn
from package import DIST, EXT, ROOT, SKILL, VERSION, package
from release import files

sys.path.insert(0, str(ROOT))
RESULT = ROOT / "results/v6"


def read(name):
    return json.loads((RESULT / name).read_text(encoding="utf-8"))


def check_hashes():
    index = (ROOT / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines()
    seen = set()
    for row in index:
        expected, name = row.split("  ", 1)
        path = ROOT / name
        assert name not in seen and not path.is_symlink() and path.resolve().is_relative_to(ROOT), name
        with path.open("rb") as f:
            assert hashlib.file_digest(f, "sha256").hexdigest() == expected, name
        seen.add(name)
    assert {
        "README.md",
        "codex/SKILL.md",
        "dist/" + EXT.name,
        "dist/" + SKILL.name,
        "dist/astra_modeler-0.8.0.zip",
        "dist/astra-modeler-codex-0.8.0.zip",
        "dist/astra_modeler-0.8.1.zip",
        "dist/astra-modeler-codex-0.8.1.zip",
        "astra_modeler/TURNAROUND-ja.md",
        "docs/v9/release-ja.md",
        "docs/v9/start.html",
        "docs/v9/design-ja.md",
        "scripts/design.py",
        "tests/turn/drawing.py",
        "docs/v9/paper/design.js",
        "docs/v9/paper/design.html.in",
        *(
            f"docs/v9/paper/{side}/{item}"
            for side in ("head", "whole")
            for item in ("layout.png", "front.png", "turnaround.json", "prompt.txt", "prompt-ja.txt")
        ),
        "docs/v9/results-ja.md",
        "docs/v9/testing-ja.md",
        "results/v9/validation.json",
        "results/v9/measurements.json",
        "results/v9/summary.json",
        "scripts/check_turn.py",
        "docs/v81/release-ja.md",
        "docs/v81/start.html",
        "docs/v81/results-ja.md",
        "docs/v81/testing-ja.md",
        "results/v81/validation.json",
        "tests/fit/distribution.py",
        "tests/fit/documentation.py",
        "examples/inputs/character/courier.json",
        "results/v6/Lyra-Studio.blend",
        "results/v7/validation.json",
        "astra_modeler/FIT-ja.md",
        "docs/v8/protocol-ja.md",
        "docs/v8/release-ja.md",
        "docs/v8/results-ja.md",
        "docs/v8/reproduce-ja.md",
        "docs/v8/start.html",
        "examples/fit/lyra-eye-contours.json",
        "results/v8/paired.json",
        "results/v8/agreement.json",
        "results/v8/blur-masks.json.gz",
        "results/v8/pixels.json",
        "results/v8/proposals.json.gz",
        "results/v8/ratings.json",
        "results/v8/surface-paired.json",
        "results/v8/surface-stress.json",
        "results/v8/visual.json",
        "results/v8/projections.json.gz",
        "results/v8/validation.json",
        "dist/Astra-0.7.0-Fit-ja.html",
        "dist/Astra-0.7.0-Locks-ja.html",
        "dist/Astra-0.7.0-Flow-ja.html",
        "dist/Astra-0.7.0-Finish-ja.html",
        "dist/Astra-0.8.0-Shape-ja.html",
        "dist/Astra-0.8.0-Hair-ja.html",
        "dist/Astra-0.8.0-Examples-ja.html",
        "dist/Astra-0.8.0-Review-ja.html",
        "dist/Astra-0.8.0-Finish-ja.html",
    } <= seen
    print("File hashes", len(index))


def check_current_assets():
    """Link the release files to the exact bytes checked during acceptance testing."""
    record = json.loads((ROOT / "results/v9/validation.json").read_text(encoding="utf-8"))
    assert record["version"] == VERSION
    actual = {name: hashlib.sha256(data).hexdigest() for name, data in files().items()}
    assert record["assets_sha256"] == actual, "Release assets changed since validation"
    for target in (EXT, SKILL):
        with zipfile.ZipFile(target) as archive:
            assert len(archive.namelist()) == record["zip_members"][target.name]
    assert record["standard_blender_build"]["identical_member_names_and_content"]
    assert record["source_executions"] == sum(record["source_tests"].values())
    runs = record["application"]["blender"]
    expected = {"4.3.2", "4.5.10", "5.0.1", "5.2.0"}
    assert set(runs) == expected, "Missing Blender acceptance test results"
    tests = record["source_tests"]
    paired = ("fit-vision", "shape-kernels", "turn-stability")
    repeats = sum(tests[name + "-cv4"] for name in paired)
    assert all(tests[name + "-cv4"] == tests[name + "-cv"] for name in paired)
    assert tests["turn-geometry"] > 0
    assert record["distinct_source_tests"] == record["source_executions"] - repeats
    assert record["package_tests"] == {"distribution": 6, "documentation": 10, "drawing": 4}
    study = record["angle_study"]
    assert study["different_sources"] == 110 and study["matched_retests"] == 36
    for name in ("measurements", "summary"):
        data = ROOT / "results/v9" / (name + ".json")
        assert study[name + "_sha256"] == hashlib.sha256(data.read_bytes()).hexdigest()
    for category in ("end_to_end", "package_integration"):
        assert set(record[category].values()) == {"pass"}, category
    localization = record["japanese_interface"]
    assert set(localization["panels"]) == expected
    from astra_modeler.i18n import strings

    assert localization["strings"] == len(strings)
    for build, run in runs.items():
        panels = set(localization["panels"][build])
        assert panels == (
            {"first", "turn", "fit", "studio", "surface"} if build == "4.5.10" else {"first", "fit", "turn"}
        )
        for key in (
            "installation_and_migration",
            "recheck",
            "tracking",
            "contour_fit",
            "turnaround",
            "depth_and_clearance",
            "blender_event_loop",
            "japanese_interface",
        ):
            assert run[key] == "pass", (build, key)
    print("Verified tested release files", VERSION, len(actual))


def trials():
    from astra_modeler.spec import fingerprint
    from astra_modeler.studio import judge, transport

    evaluations = read("evaluations.json")
    responses = read("answers.json")
    ledger = [responses["pilot"]]
    counts = read("counts.json")
    pairs = {mode: [] for mode in counts}
    for label, payload in responses.items():
        if label == "pilot":
            continue
        standard = "standard" in payload
        for mode in counts if standard else (None,):
            calls = payload[mode] if mode else payload
            record = evaluations[label][mode] if mode else evaluations[label]
            assert record["id"] == fingerprint({k: v for k, v in record.items() if k != "id"})
            assert record["call_fingerprints"] == [fingerprint(s) for s in calls]
            assert transport.usage(calls) == record["usage"]
            ledger += calls
            for candidate, item in record["results"].items():
                evidence = [s for s in calls if s["candidate"] == candidate]
                for axis, choice in item["votes"].items():
                    observed = [s for s in evidence if axis in s["answers"]]
                    assert {tuple(s["order"]) for s in observed} == {
                        (candidate, "base"),
                        ("base", candidate),
                    }
                    assert judge.vote(observed, axis, record["threshold"]) == choice, (axis, label, mode)
                for axis, pair in item.get("scores", {}).items():
                    observed = [s for s in evidence if "A_" + axis in s["answers"]]
                    assert {k: judge.stats(observed, axis, k, "score") for k in pair} == pair
                assert item["adopt"] is (not item["blocked"])
                if mode:
                    pairs[mode].append((record["study"], candidate, item))
    assert transport.usage(ledger) == evaluations["usage"]
    assert len(ledger) == 211
    for mode, items in pairs.items():
        expected = counts[mode]
        assert (
            len(items) == expected["n"] == 22
            and sum(r["adopt"] for _, _, r in items) == expected["adopted"]
        )
        assert {
            axis: dict(Counter(r["votes"][axis] for _, _, r in items)) for axis in expected["votes"]
        } == expected["votes"]
    assert [(s, c) for s, c, _ in pairs["standard"]] == [(s, c) for s, c, _ in pairs["adjacent"]]
    timeline = evaluations["loop"]
    loop = [call for key, group in responses.items() if key.startswith(("01-", "02-")) for call in group]
    assert timeline["usage"] == transport.usage(loop)
    assert [s["action"] for s in timeline["steps"]] == ["rollback", "keep"]
    assert timeline["initial"] == timeline["final"]
    print("A/B", len(pairs["standard"]), "pairs × 2 layouts,", len(ledger), "receipts including pilot")
    return evaluations


def model():
    from astra_modeler.spec import digest, fingerprint

    static = read("verification.json")
    audit = read("audit.json")
    motion = read("motion.json")
    assert static["file"] == audit["file"] == digest(RESULT / "Lyra-Studio.blend")
    recipe = json.loads((ROOT / "examples/inputs/studio/lyra.json").read_text(encoding="utf-8"))[
        "character"
    ][0]
    assert static["recipe"] == motion["recipe"] == audit["recipe"] == fingerprint(recipe)
    for check in (static, audit, motion):
        assert check["status"] == "pass" and not check["mismatches"]
        assert check["stage"] == "reopened" and check["meshes"] == 323
        assert len(check["checks"]) == 14 and set(check["checks"].values()) == {"pass"}
    assert len(static["views"]) == 10 and all(
        v["match"]["status"] == "pass" for v in static["views"].values()
    )
    assert len(static["expressions"]) == 6 and all(r["active"] > 0 for r in static["expressions"].values())
    assert motion["motion"] and list(map(int, motion["frames"])) == [1, 12, 43, 60, 96]
    assert {k: len(v) for k, v in audit["audit"].items()} == dict(face=18, turn=16, details=10, blink=4)
    assert all(s["active"] == s["expected"] > 0 for s in audit["audit"]["blink"].values())
    assert len(read("angles.json")) == 48
    assert read("reference.json")["pairs"][0]["status"] == "consistent"
    probes = read("probes.json")
    assert (
        probes["recipe"] == static["recipe"]
        and len(probes["coarse"]) == 24
        and len(probes["refined"]) == 10
    )
    chosen = {r["id"]: r["locks"] for r in probes["refined"] if "id" in r}
    options = json.loads((ROOT / "examples/studio/elevated.json").read_text(encoding="utf-8"))["candidates"]
    assert chosen == {r["id"]: r["patch"]["hair"]["locks"] for r in options}
    print(
        "Lyra", static["meshes"], "meshes, 10 matched views, 6 expressions, 48 inspections, 5 motion frames"
    )


def report(evaluations):
    text = (DIST / "Astra-0.6.0-Review-ja.html").read_text(encoding="utf-8")
    before, after = (ROOT / "docs/v6/review.html").read_text(encoding="utf-8").split("/*ASTRA_DATA*/")
    assert text.startswith(before) and text.endswith(after)
    assert all(tag not in text for tag in ('src="http', "/workspace/", "OPENAI_API_KEY"))
    data = json.loads(text[len(before) : -len(after)])
    assert data["counts"] == read("counts.json") and data["usage"] == evaluations["usage"]
    assert data["combined"] == evaluations["combined"]["results"]["combined"]
    assert len({r["pair"] for r in data["pairs"]}) == len(data["pairs"]) == 22
    assert sum(map(len, data["inspection"].values())) == 53
    images = {
        data["original"],
        *data["before"].values(),
        *data["after"].values(),
        *data["expressions"].values(),
    }
    from astra_modeler.spec import fingerprint

    studied = read("elevated.json")
    assert studied["id"] == fingerprint({k: v for k, v in studied.items() if k != "id"})
    review = read("observations.json")
    assert review["study"] == studied["id"]
    assert {r["candidate"] for r in review["observations"]} == set(data["hairStudy"])
    for record in studied["candidates"]:
        key = record["id"]
        design = data["hairStudy"][key]
        assert record["passed"] and not record["correction"]
        assert record["recipe_id"] == fingerprint(design["recipe"]["character"][0])
        if key != "base":
            assert design["recipe"] == read("Lyra-" + key + ".json")
            proof = read(key + "-reopened.json")
            assert proof["recipe"] == record["recipe_id"] and proof["status"] == "pass"
            assert (
                proof["reference"] == studied["id"]
                and len(proof["views"]) == 8
                and len(proof["expressions"]) == 4
            )
            assert all(v["match"]["status"] == "pass" for v in proof["views"].values())
        observations = read("high-" + key + ".json")
        assert len(observations["checks"]) == 14 and set(observations["checks"].values()) == {"pass"}
        for name, shot in design["views"].items():
            assert record["frames"][name]["sha256"].startswith(shot["key"])
            images.add(shot["key"])
            if shot["ratio"] is not None:
                left = name == "left" or name.endswith("_l")
                pitch = 35 if name.startswith("upper") else 45 if name.startswith("steep") else 0
                (eye,) = [
                    v
                    for v in observations["visibility"]
                    if v["side"] == ("L" if left else "R")
                    and v["yaw"] == (-45 if left else 45)
                    and v.get("pitch", 0) == pitch
                ]
                assert eye["ratio"] == shot["ratio"] == round(eye["visible"] / eye["bare"], 5)
    for shots in data["inspection"].values():
        images.update(i["key"] for i in shots)
    for pair in data["pairs"]:
        for keys in pair["views"].values():
            images.update(keys)
    assert images == data["images"].keys()
    for image in data["images"].values():
        assert image.startswith("data:image/webp;base64,")
        webp = base64.b64decode(image.split(",", 1)[1], validate=True)
        assert webp[:4] == b"RIFF" and webp[8:12] == b"WEBP"
    print("Offline report", len(data["images"]), "images")


def main():
    if not __debug__:
        sys.exit("Run without Python optimization flags")
    validation = read("validation.json")
    assert sum(validation["suites"].values()) == validation["total"] == 230
    assert validation["blender_tests"] == 217 and validation["offline_python"] == 13
    assert validation["isolated_install"] == validation["report_dom"] == "pass"
    assert validation["human_ballots"] == 0
    # Compare 0.6 to the archived bytes. Only the current pair should match the working source.
    for name in ("astra_modeler-0.6.0.zip", "astra-modeler-codex-0.6.0.zip"):
        entry = validation["packages"][name]
        assert entry["sha256"] == hashlib.sha256((DIST / name).read_bytes()).hexdigest()
        assert entry["studio"] == entry["surface"] == "pass"
    for archive in (EXT, SKILL):
        package(archive, validate=True)
    check_current_assets()
    check_fit()
    check_shape()
    check_turn()
    model()
    report(trials())
    check_hashes()
    print("Release checks passed")


if __name__ == "__main__":
    main()
