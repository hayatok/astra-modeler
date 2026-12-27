# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify offline evidence, eligibility and shipping archives. No Blender or third-party imports."""
# ruff: noqa: E402

import ast
import base64
import hashlib
import json
import math
import sys
import zipfile
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch

from check_fit import exhaustive_shifts, viewer
from package import DIST, ROOT

sys.path[:0] = [str(ROOT), str(ROOT / "tests/shape")]
import ablation
import agreement
import analysis
import cases
import decisions
import gallery
import observation
import reference
import replay
import score
import sensitivity
import stress
import surface

from astra_modeler.fit import decision
from astra_modeler.spec import fingerprint
from astra_modeler.studio import options

RESULT = ROOT / "results/v8"
VERSION = "0.8.0"
EXT = DIST / f"astra_modeler-{VERSION}.zip"
SKILL = DIST / f"astra-modeler-codex-{VERSION}.zip"


def archived_source(path):
    """Read the released source, even when the current UI has changed."""
    if path.startswith("astra_modeler/"):
        with zipfile.ZipFile(EXT) as z:
            return z.read(path.removeprefix("astra_modeler/"))
    if path in {
        "tests/shape/blender_checks.py",
        "tests/shape/reference.py",
        "tests/shape/native.py",
        "tests/shape/ablation.py",
    }:
        return (RESULT / "legacy" / (path.rsplit("/", 1)[1] + ".txt")).read_bytes()
    return (ROOT / path).read_bytes()


def read(key):
    return analysis.read(RESULT / (key + ".json"))


def hashed(entry):
    assert entry["id"] == fingerprint({k: v for k, v in entry.items() if k != "id"})


def check_method():
    frozen = read("method")
    assert frozen["trial_seed"] == cases.SEEDS["test"]
    assert frozen["pilot_seed"] == cases.SEEDS["pilot"]
    assert frozen["stress_seed"] == stress.SEED
    assert frozen["controls"] == dict(baseline=1, extended=3, shape=1)
    assert frozen["comparison"] == "0.7.0"
    old = DIST / "astra_modeler-0.7.0.zip"
    assert hashlib.sha256(old.read_bytes()).hexdigest() == frozen["prior_zip_sha256"]
    assert {
        "tests/shape/project.py",
        "tests/shape/score.py",
        "astra_modeler/fit/contour.py",
        "astra_modeler/fit/shape.py",
        "astra_modeler/fit/decision.py",
        "docs/v8/protocol-ja.md",
    } <= frozen["method"].keys()
    for path, signature in frozen["method"].items():
        assert path.startswith(("astra_modeler/", "tests/shape/", "docs/v8/"))
        assert hashlib.sha256(archived_source(path)).hexdigest() == signature, path
        # v0.8.1 carried v0.8.0's fit method forward. v0.9 has a separate bound study.
        if path.startswith("astra_modeler/fit/"):
            with zipfile.ZipFile(DIST / "astra_modeler-0.8.1.zip") as previous:
                assert previous.read(path.removeprefix("astra_modeler/")) == archived_source(path), path
    print("Checked source comparison and frozen method")


def check_archive():
    validation = read("validation")
    assert validation["version"] == VERSION == "0.8.0"
    for target in (EXT, SKILL):
        with zipfile.ZipFile(target) as z:
            assert z.testzip() is None
        assert hashlib.sha256(target.read_bytes()).hexdigest() == validation["packages"][target.name]
    assert validation["human_ballots"] == 0
    assert validation["tests"] and all(n > 0 for n in validation["tests"].values())
    assert sum(validation["tests"].values()) == validation["total"]
    assert len(validation["applications"]) >= 1
    for version, done in validation["applications"].items():
        assert all(
            done[k] == "pass" for k in ("install", "upgrade", "relocation", "shape", "flow", "native")
        ), version
    for path, sha in validation["sources"].items():
        assert path.startswith(("astra_modeler/", "tests/shape/", "docs/v8/"))
        assert hashlib.sha256(archived_source(path)).hexdigest() == sha, path
    print("Checked package versions and evidence sources")


def check_fit_case(report, data, part):
    hashed(report)
    row = analysis.read(ROOT / "examples/inputs/character/courier.json")["character"][0]
    assert report["part"] == part and report["solver"] == "shape" and report["stability_px"] == 1
    assert report["source"] == fingerprint(row) == data["source"]
    assert report["backend"]["name"] == "opencv"
    guide = SimpleNamespace(**report)
    base = report["candidates"][0]
    assert not base["blocked"] and base["recipe_id"] == report["source"]
    assert base["shape"]["probes"] > 0 and min(base["shape"]["support"].values()) > 0
    assert all(base["files"][k] == v for k, v in data["inputs"].items())
    for entry in report["candidates"][1:]:
        assert fingerprint(options.proposed(row, part, entry["patch"])) == entry["recipe_id"]
        assert entry["blocked"] == decision.blocked(guide, entry["targets"], dict(checks=entry["checks"]))
        rebuilt = deepcopy(entry)
        for key in ("stability", "rig_delta", "eligible", "comparisons", "reasons"):
            rebuilt.pop(key, None)
        decision.evaluate(guide, base, base, rebuilt)
        assert rebuilt == entry
    choice = reference.best(report)
    assert choice["eligible"] and choice["id"] == data["new"]["selection"]
    assert len(choice["visibility"]) == 22
    assert choice["stability"]["passes"] == choice["stability"]["total"] == 9
    assert choice["rig_delta"]["status"] == "same" and choice["changes"]
    assert data["base"] == reference.outline(base)
    assert all(data["new"][k] == v for k, v in reference.outline(choice).items())
    assert data["new"]["mean_contour_px"] < data["prior"]["mean_contour_px"]
    if part == "eyes":
        assert {x["key"] for x in choice["changes"]} == {
            "spacing",
            "eye_height",
            "eyes",
            "iris",
            "tilt",
            "openness",
        }
        assert data["new"]["report"] == report["id"]
        assert report["guide"] == analysis.read(ROOT / "examples/fit/lyra-eye-contours.json")
        assert any("shift_sensitive" in c["reasons"] for c in report["candidates"])
    else:
        assert set(report["selected_locks"]) == set(choice["patch"]["hair"]["locks"])
        assert all(x["axis"] != 1 for x in choice["changes"])
        assert any("rig_hierarchy_changed" in c["reasons"] for c in report["candidates"])


def check_real():
    results = []
    for part, kind in [("eyes", "Shape"), ("hair", "Hair")]:
        report = read(part)
        data = read(part + "-comparison")
        check_fit_case(report, data, part)
        viewer(report, kind, version=VERSION, archive=EXT)
        results.append(data)
    check = read("finish")
    hashed(check)
    assert check["status"] == "clear" and not check["context_warnings"] and not check["warnings"]
    assert check["reports"]["study"] == read("hair")["id"]
    assert check["candidate"] == results[1]["new"]["selection"]
    assert check["against"] == "stage" and check["stage"]["rigs"] == check["baseline_stage"]["rigs"]
    assert len(check["angles"]) == 12 and check["stage"]["ink"]
    target = check["targets"]["fringe"]
    assert target["after_gain"]["contour_px"] > 0
    assert target["baseline"]["contour_px"] > target["finished"]["contour_px"]
    assert target["without_ink"]["contour_px"] == target["recipe"]["contour_px"]
    viewer(check, "Finish", version=VERSION, archive=EXT)
    return results


def compare_trials():
    main = read("paired")
    groups = main["cases"]
    assert set(groups) == {"eyes", "hair"}
    assert main["summary"] == score.summary(groups)
    assert all(v["n"] == 24 and v["gate"] for v in main["summary"].values())
    secondary = read("secondary")
    assert analysis.outline(main, secondary["extended"]) == {
        k: v for k, v in secondary.items() if k != "extended"
    }
    for items in groups.values():
        for item in items:
            for cand in (item["new"], item["prior"], secondary["extended"][item["case"]]):
                assert cand["seconds"] > 0 and cand["attempts"] >= cand["pass_count"] >= 0
                assert cand["exposure_loss"] <= 0.050001
                if cand["selection"] == "base":
                    assert not cand["pass_count"] and cand["distances"] == item["base"]["distances"]
                else:
                    assert not cand["blocked"] and cand["pass_count"] > 0
    noisy = read("stress")
    assert stress.summarize(noisy["cases"]) == noisy["summary"]
    replay.verify(RESULT)
    return main


def check_scores(main):
    data = read("ratings")
    models = read("models")
    tree = ast.parse((ROOT / "tests/shape/perception.py").read_text(encoding="utf-8"))
    config = {
        statement.targets[0].id: ast.literal_eval(statement.value)
        for statement in tree.body
        if isinstance(statement, ast.Assign)
        and isinstance(statement.targets[0], ast.Name)
        and statement.targets[0].id in {"SOURCES", "PROMPTS"}
    }
    assert models["models"] == config["SOURCES"] == data["models"]
    assert models["prompts"] == config["PROMPTS"] == data["prompts"]
    assert len(data["models"]) == 3 and len(data["prompts"]) == 2
    assert set(data["models"]) == {k.split("/")[0] for k in models["files"] if k.endswith(".safetensors")}
    assert len(models["files"]) == 16 and all(len(bytes.fromhex(x)) == 32 for x in models["files"].values())
    seen = {}
    for case in data["cases"].values():
        for shots in case.values():
            for row in shots:
                signature = (row["text"], row["waifu"])
                assert seen.setdefault(row["sha256"], signature) == signature
    assert analysis.perception(main, data, read("pixels")) == read("visual")
    for case in data["cases"].values():
        for shots in case.values():
            for row in shots:
                assert len(row["sha256"]) == 64 and 0 <= row["waifu"] <= 10
                assert (
                    0 <= row["mae"] <= 255
                    and 0 <= row["cosine_distance"] <= 2
                    and math.isfinite(row["text"])
                )
    assert agreement.compare(RESULT) == read("agreement")
    assert observation.group_results(main, read("blind"), read("blind-extra")) == read("observation")


def unpack(kind, name):
    path = DIST / f"Astra-{VERSION}-{kind}-ja.html"
    html = path.read_text(encoding="utf-8")
    left, right = (ROOT / "docs/v8" / name).read_text(encoding="utf-8").split("@@DATA@@")
    assert html.startswith(left) and html.endswith(right)
    assert not any(s in html for s in ('src="http', "/workspace/", "OPENAI_API_KEY"))
    data = json.loads(html[len(left) : -len(right)])
    for image in data["images"]:
        assert image.startswith("data:image/webp;base64,")
        blob = base64.b64decode(image.split(",", 1)[1], validate=True)
        assert blob[:4] == b"RIFF" and blob[8:12] == b"WEBP"
    return data


def check_review(main, real):
    review = unpack("Review", "compare.html")
    assert not review["pilot"] and not review["full"] and review["summary"] == main["summary"]
    assert review["angles"] == [list(v) for v in gallery.HOLDOUT]
    assert [item["key"] for item in review["cases"]] == [
        part + f"{n:02}" for n in gallery.SAMPLE for part in ("eyes", "hair")
    ]
    seen = set()
    for item in review["cases"]:
        row = main["cases"][item["part"]][item["index"] - 1]
        assert item["key"] == row["case"]
        assert item["scores"] == {k: gallery.compact(row[k]) for k in ("base", "prior", "new")}
        assert set(item["views"]) == {"base", "goal", "prior", "new"}
        for shots in item["views"].values():
            assert len(shots) == 3
            seen.update(shots)
    assert seen == set(range(len(review["images"])))
    examples = unpack("Examples", "illustration.html")
    assert [p["scores"] for p in examples["panels"]] == real
    assert [p["part"] for p in examples["panels"]] == ["eyes", "hair"]
    indices = set()
    for panel in examples["panels"]:
        assert set(panel["images"]) == set(panel["traces"]) == {"art", "base", "prior", "new"}
        indices.add(panel["images"]["art"])
        for key in ("base", "prior", "new"):
            assert len(panel["images"][key]) == 3
            indices.update(panel["images"][key])
            assert panel["traces"][key].keys() == panel["traces"]["art"].keys()
    assert indices == set(range(len(examples["images"])))
    print("Checked blind review and real reference examples")


# Python 3.11's built-in sum can lose a last bit in the archived mean_gain_units.
# Use compensated summation for that module's float mean during the v0.8 replay only.
# Keep exact equality for the complete candidate, including every threshold decision.
@patch.object(decision, "sum", math.fsum if sys.version_info < (3, 12) else sum, create=True)
@exhaustive_shifts()
def check_shape():
    if not __debug__:
        raise RuntimeError("Do not disable assertions")
    check_method()
    check_archive()
    verified = check_real()
    primary = compare_trials()
    assert sensitivity.archived(RESULT) == read("sensitivity")
    ablation.verify(RESULT)
    surface.verify(RESULT)
    decisions.verify(RESULT)
    check_scores(primary)
    check_review(primary, verified)


if __name__ == "__main__":
    check_shape()
