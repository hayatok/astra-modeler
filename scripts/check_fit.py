# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the recorded Reference Fit study with the stdlib, including its admission decisions."""

import base64
import hashlib
import json
import sys
import zipfile
from copy import deepcopy
from importlib.util import find_spec, module_from_spec, spec_from_file_location
from statistics import median
from types import SimpleNamespace
from unittest.mock import patch

from package import DIST, ROOT

sys.path.insert(0, str(ROOT))
RESULT = ROOT / "results/v7"
VERSION = "0.7.0"
EXT = DIST / f"astra_modeler-{VERSION}.zip"
SKILL = DIST / f"astra-modeler-codex-{VERSION}.zip"


def read(name):
    return json.loads((RESULT / (name + ".json")).read_text(encoding="utf-8"))


def packages():
    validation = read("validation")
    assert validation["version"] == VERSION
    suites = validation["suites"]
    assert sum(suites.values()) == validation["total"] == 300
    assert suites["fit-blender"] == 22 and suites["fit-gates"] == 16
    assert validation["blender_tests"] == 239 and validation["offline_python"] == 61
    assert suites["fit-safety"] == 23 and suites["fit-vision"] == 9
    assert (
        sum(suites[k] for k in ("external", "fit-gates", "fit-safety", "fit-vision"))
        == validation["offline_python"]
    )
    assert validation["native"]["timers"] > 3
    for key in ("flow", "picker", "recheck"):
        assert validation["fit_html"][key] == "pass"
    trials = validation["optical_flow"]
    assert {e["opencv"] for e in trials} == {"4.11.0", "5.1.0"}
    for trial in trials:
        assert trial["stability"] == 81 and len(trial["views"]) == 2
        assert all(before > 3 and after < 0.1 for before, after in trial["views"].values())
        assert any("visibility_loss" in issue for issue in trial["blocked_negative"])
        mixed = trial["mixed"]
        assert mixed["eligible"] == ["r1-Wispy-half"]
        assert mixed["blocked_loss"] > 0.25 and mixed["accepted_loss"] == 0
        assert mixed["stability"] == 81
        assert all(before > after + 0.8 for before, after in mixed["views"].values())
        assert max(abs(a - b) for a, b in zip(trial["recovered"], trial["requested"], strict=True)) < 0.001
    assert all(
        validation[k] == "pass" for k in ("isolated_install", "manifest", "legacy_cli", "report_dom")
    )
    assert validation["fit_html"]["corrected_foreground"] == [16807, 16758]
    for matrix in validation["additional_bpy_modules"]:
        assert matrix["fit_blender"] == 22 and matrix["roundtrip"] == "pass"
    assert set(validation["applications"]) == {"4.3.2", "4.5.10", "5.0.1", "5.2.0"}
    for item in validation["applications"].values():
        assert 0 <= item["cancel_seconds"] < 5
        assert all(item[name] == "pass" for name in ("upgrade", "relocation", "restore", "flow", "native"))
    for archive in (EXT, SKILL):
        with zipfile.ZipFile(archive) as z:
            assert z.testzip() is None
        entry = validation["packages"][archive.name]
        assert entry["sha256"] == hashlib.sha256(archive.read_bytes()).hexdigest()
        assert entry["fit"] == entry["studio"] == entry["surface"] == "pass"


def experiments():
    from astra_modeler.spec import digest

    kernels = read("kernels")
    assert kernels["repeat"] == 7 and len(kernels["panels"]) == 3
    for panel in kernels["panels"].values():
        assert panel["largest_pixels_changed"] == 0
        assert max(panel[k]["max_abs_error_px"] for k in ("detail", "silhouette")) < 0.000016
    timing = read("timing")
    samples = timing["samples"]
    assert len(samples) == 10 and all(s["hashes"] == samples[0]["hashes"] for s in samples)
    for name in ("builtin", "opencv"):
        selection = [v for v in samples if v["backend"]["name"] == name]
        assert len(selection) == 5 and len({v["id"] for v in selection}) == 1
        times = [v["seconds"] for v in selection]
        assert timing["seconds"][name] == dict(median=median(times), low=min(times), high=max(times))
    study = read("segmentation")
    scores = [(x["swatches"], x["grabcut"]) for v in study["views"] for x in v["results"]]
    assert len(scores) == 45 and len(study["views"]) == 15
    delta = [b - a for a, b in scores]
    assert study["stats"] == dict(
        pairs=len(scores),
        medians=list(map(median, zip(*scores))),
        wins=sum(d > 0 for d in delta),
        losses=sum(d < 0 for d in delta),
        median_delta=median(delta),
    )
    sparse = read("sparse")
    assert sparse["image"] == digest(ROOT / "examples/inputs/character/reference.png")
    assert sparse["points"] == digest(ROOT / "tests/fit/illustration.json")
    assert len(sparse["samples"]) == 9 and sparse["samples"][4]["offset"] == [0, 0]
    for key, summary in sparse["stats"].items():
        values = [row[key] for row in sparse["samples"]]
        counts = [64 - len(v["missed"]) - len(v["extra"]) for v in values]
        assert counts == [v["correct"] for v in values]
        assert summary == dict(low=min(counts), median=median(counts), high=max(counts), center=counts[4])
    print("Reference Fit · 3 kernel panels, 10 timings, 45 segmentation pairs, 9 point trials")


def study(*, protected):
    from astra_modeler.fit import decision
    from astra_modeler.spec import fingerprint
    from astra_modeler.studio import options

    report = read("rig" if protected else "lyra")
    prefix = "rig-" if protected else ""
    plan = read(prefix + "plan")
    studio = read(prefix + "studio")
    for data in (report, plan, studio):
        assert data["id"] == fingerprint({k: v for k, v in data.items() if k != "id"})
    row = json.loads((ROOT / "examples/inputs/character/courier.json").read_text(encoding="utf-8"))[
        "character"
    ][0]
    assert report["source"] == plan["source"] == studio["source"] == fingerprint(row)
    guide = SimpleNamespace(**report)
    items = {c["id"]: c for c in report["candidates"]}
    base = items["base"]
    assert base["recipe_id"] == report["source"]
    assert guide.stability_px == 1 and guide.stop == ("round_limit" if protected else "no_eligible_step")
    assert not base["blocked"] and set(base["checks"].values()) == {"pass"}
    stress = read(prefix + "stability")
    if protected:
        assert stress["report"] == report["id"]
    independent = stress["results"]
    for key, item in list(items.items())[1:]:
        assert fingerprint(options.proposed(row, "hair", item["patch"])) == item["recipe_id"]
        assert item["blocked"] == decision.blocked(guide, item["targets"], dict(checks=item["checks"]))
        copy = deepcopy(item)
        parent = base if key.startswith("r1-") else items["r1-half"]
        for field in ("reasons", "comparisons", "stability", "eligible"):
            del copy[field]
        if protected:
            del copy["rig_delta"]
        decision.evaluate(guide, base, parent, copy)
        assert copy == item
        if protected:
            # The independent replay combines image and rig gates. The report shows both separately.
            expected = independent[key]
            if item["rig_delta"]["status"] == "changed":
                assert not item["eligible"] and expected["passes"] == 0
                assert expected["reasons"]["rig_hierarchy_changed"] == expected["total"] == 9
                continue
            assert item["rig_delta"]["status"] == "same"
        if parent is base:
            assert independent[key] == {
                k: v for k, v in item["stability"].items() if k != "example_failure"
            }
    assert plan == decision.plan(report)
    selected = "r1-quarter" if protected else "r1-half"
    assert [e["id"] for e in plan["candidates"]] == [selected]
    assert [c["id"] for c in studio["candidates"]] == ["base", selected]
    assert all(c["recipe_id"] == items[c["id"]]["recipe_id"] and c["passed"] for c in studio["candidates"])
    return report


def reopened(report):
    from astra_modeler.spec import fingerprint

    records = {e["id"]: e for e in report["candidates"]}
    full = records["r1-full"]
    assert full["rig_delta"]["added"] == ["Hair.Parting.A", "Hair.Parting.B"]
    assert full["rig_delta"]["removed"] == ["Hair.Crest.A", "Hair.Crest.B"]
    assert len(full["rig"]["parents"]) == 146
    assert records["r1-half"]["reasons"] == ["rig_hierarchy_changed"]
    assert records["r1-quarter"]["comparisons"][0]["max_visibility_loss"] == 0
    ink = {}
    for key, suffix, count in (
        ("base", "base", 146),
        ("r1-half", "half", 144),
        ("r1-quarter", "quarter", 146),
    ):
        receipt = read("saved-" + key)
        entry = records[key]
        assert (
            receipt["status"] == "pass" and receipt["choice"] == key and receipt["report"] == report["id"]
        )
        assert receipt["recipe"] == entry["recipe_id"]
        assert receipt["parents"] == fingerprint(entry["rig"]["parents"])
        assert receipt["count"] == len(entry["rig"]["parents"]) == count
        trial = read("ink-" + suffix)
        assert trial["id"] == fingerprint({k: v for k, v in trial.items() if k != "id"})
        assert trial["file"] == receipt["file"] and trial["recipe"] == entry["recipe_id"]
        assert trial["tolerances_px"] == list(range(1, 6)) and trial["modifiers"] == 179
        scans = {t["scale"]: t["targets"]["fringe"] for t in trial["runs"]}
        assert sorted(scans) == [0, 0.5, 1.0, 1.5, 2.0]
        assert scans[1]["changed_pixels"] == 0
        assert scans[0]["mask_sha256"] == entry["files"]["fringe.model.png"]
        ink[suffix] = scans
    assert all(ink["base"][k]["contour_px"] > ink["half"][k]["contour_px"] for k in ink["base"])
    assert ink["base"][1]["f1"][1] > ink["half"][1]["f1"][1]
    print("Reopened Lyra · 3 armature hierarchies, 5 line widths, 5 F1 tolerances")


def single_lock(report):
    from astra_modeler.fit import decision
    from astra_modeler.spec import fingerprint
    from astra_modeler.studio import options

    study = read("wispy")
    studio = read("wispy-studio")
    ink = read("ink-wispy")
    proof = read("saved-wispy")
    for data in (study, studio, ink):
        assert fingerprint({k: v for k, v in data.items() if k != "id"}) == data["id"]
    config = json.loads((ROOT / "examples/fit/lyra-wispy.json").read_text(encoding="utf-8"))
    assert study["guide"] == config == dict(report["guide"], locks=["Wispy"])
    assert study["source"] == report["source"] == studio["source"]
    assert study["frames"] == report["frames"] and study["targets"] == report["targets"]
    base, full, half = study["candidates"]
    assert base["files"]["fringe.mask.png"] == report["candidates"][0]["files"]["fringe.mask.png"]
    assert base["files"]["fringe.model.png"] == report["candidates"][0]["files"]["fringe.model.png"]
    plan = read("wispy-plan")
    assert decision.plan(study) == plan
    row = json.loads((ROOT / "examples/inputs/character/courier.json").read_text(encoding="utf-8"))[
        "character"
    ][0]
    alternatives = options.choices(row, "hair", plan)
    for result, choice, render in zip((base, full, half), alternatives, studio["candidates"], strict=True):
        assert render["passed"] and result["id"] == choice["id"] == render["id"]
        assert result["recipe_id"] == render["recipe_id"] == fingerprint(choice["row"])
        if result is not base:
            assert set(result["patch"]["hair"]["locks"]) == {"Wispy"}
            replay = deepcopy(result)
            for name in ("reasons", "comparisons", "stability", "eligible", "rig_delta"):
                del replay[name]
            decision.evaluate(SimpleNamespace(**study), base, base, replay)
            assert replay == result and result["eligible"]
            assert result["stability"]["passes"] == 9
            assert result["comparisons"][0]["max_visibility_loss"] == 0
    assert proof["file"] == ink["file"] and proof["recipe"] == full["recipe_id"] == ink["recipe"]
    assert proof["report"] == study["id"] and proof["parents"] == fingerprint(base["rig"]["parents"])
    assert proof["status"] == "pass" and proof["count"] == 146 and proof["choice"] == full["id"]
    matched = 0
    for previous, current in zip(read("ink-base")["runs"], ink["runs"], strict=True):
        assert previous["scale"] == current["scale"]
        a, b = (trial["targets"]["fringe"] for trial in (previous, current))
        assert a["contour_px"] > b["contour_px"] and a["iou"] < b["iou"]
        matched += sum(y > x for x, y in zip(a["f1"], b["f1"], strict=True))
    assert matched == 24
    print(
        "One-lock experiment · unchanged bone hierarchy, 5/5 lower mean distances, 24/25 higher F1 values"
    )


def rounds(report):
    from astra_modeler.fit import decision
    from astra_modeler.spec import fingerprint
    from astra_modeler.studio import options

    trial = read("rig-rounds")
    assert trial["id"] == fingerprint({k: v for k, v in trial.items() if k != "id"})
    assert trial["backend"]["opencv"] == "4.11.0"
    for key in ("source", "targets", "guide", "frames", "stamp", "limits", "stability_px"):
        assert trial[key] == report[key]
    assert trial["stop"] == "no_eligible_step"
    baseline, *items = trial["candidates"]
    assert baseline["files"] == report["candidates"][0]["files"]
    assert len(items) == 9
    row = json.loads((ROOT / "examples/inputs/character/courier.json").read_text(encoding="utf-8"))[
        "character"
    ][0]
    parent = baseline
    for level in (1, 2, 3):
        accepted = []
        for item, label in zip(
            items[(level - 1) * 3 : level * 3], ("full", "half", "quarter"), strict=True
        ):
            assert item["id"] == f"r{level}-{label}"
            assert item["recipe_id"] == fingerprint(options.proposed(row, "hair", item["patch"]))
            replay = {
                k: v
                for k, v in item.items()
                if k not in ("eligible", "reasons", "comparisons", "stability", "rig_delta")
            }
            decision.evaluate(SimpleNamespace(**trial), baseline, parent, replay)
            assert replay == item
            if item["eligible"]:
                accepted.append(item)
                assert item["stability"]["passes"] == 9 and item["rig_delta"]["status"] == "same"
        assert [entry["id"] for entry in accepted] == ([f"r{level}-quarter"] if level < 3 else [])
        if accepted:
            parent = accepted[0]
    assert decision.plan(trial) == read("rig-rounds-plan")
    print("Iterated Fit · two guarded rounds, then no admissible step")


def picker(report, payload):
    import lock_picker

    from astra_modeler.spec import fingerprint
    from astra_modeler.studio import options

    trials = [report, read("wispy"), *(read("locks-" + str(k)) for k in (1, 2, 3, 5, 6))]
    data = lock_picker.cases(trials)
    assert set(data["choices"]) == set(range(1, 8))
    assert [data["fringe"][k]["columns"] for k in data["locks"]] == [13, 22, 20]
    view = payload["candidates"][0]
    data.update(names=view["pieces"], preview=view["previews"]["face"], ids=view["ids"]["face"])
    text = (DIST / ("Astra-" + VERSION + "-Locks-ja.html")).read_text(encoding="utf-8")
    assert text == lock_picker.render(data)
    assert not any(tag in text for tag in ('src="http', "/workspace/", "OPENAI_API_KEY"))
    row = json.loads((ROOT / "examples/inputs/character/courier.json").read_text(encoding="utf-8"))[
        "character"
    ][0]
    accepted = []
    count = 0
    for trial in trials:
        for c in trial["candidates"][1:]:
            count += 1
            assert c["recipe_id"] == fingerprint(options.proposed(row, "hair", c["patch"]))
            if c["eligible"]:
                assert c["rig_delta"]["status"] == "same" and c["stability"]["passes"] == 9
                accepted.append((c["targets"]["fringe"]["contour_px"], trial["guide"]["locks"], c["id"]))
    assert count == 19 and len(accepted) == 7 and min(accepted)[1:] == (["Wispy"], "r1-full")

    def reject(func, *args):
        try:
            func(*args)
        except ValueError:
            return
        raise AssertionError("Expected invalid picker input to be rejected")

    reject(lock_picker.cases, [report, report])
    reject(lock_picker.cases, [trials[1], report])
    reject(lock_picker.cases, [report], "hairline")
    reject(lock_picker.verify, read("rig-rounds"))
    for reason in (
        "damaged",
        "wrong_backend",
        "wrong_mask",
        "edited",
        "external",
        "changed_result",
        "wrong_lock",
    ):
        altered = deepcopy(trials[1])
        if reason == "damaged":
            altered["id"] = "0" * 64
            reject(lock_picker.verify, altered)
            continue
        if reason == "wrong_backend":
            altered["backend"]["opencv"] = "0"
        elif reason == "wrong_mask":
            altered["candidates"][0]["files"]["fringe.model.png"] = "0" * 64
        elif reason == "edited":
            altered["edited"] = ["fringe"]
        elif reason == "external":
            altered["guide"]["targets"][0]["source"] = {"mask": "file.png"}
        elif reason == "changed_result":
            altered["candidates"][1]["eligible"] = False
        elif reason == "wrong_lock":
            altered["candidates"][1]["patch"]["hair"]["locks"]["Parting"] = {"tip": [0, 0, 0.05]}
        altered["stamp"] = fingerprint([altered["frames"], altered["guide"], altered["targets"]])
        altered["id"] = fingerprint({k: v for k, v in altered.items() if k != "id"})
        reject(lock_picker.cases, [report, altered])
    print("Lock picker · 7 selections, 19 measured proposals, 7 eligible, 11 invalid inputs rejected")


def finish_series():
    from astra_modeler.spec import fingerprint
    from astra_modeler.studio import options

    run = read("reopened-series")
    studio = read("selection-studio")
    for record in (run, studio):
        assert record["id"] == fingerprint({k: v for k, v in record.items() if k != "id"})
    cases = run["cases"]
    assert len(cases) == 10
    pooled = read("selection-plan")
    row = json.loads((ROOT / "examples/inputs/character/courier.json").read_text(encoding="utf-8"))[
        "character"
    ][0]
    assert studio["source"] == fingerprint(row)
    for alt, render in zip(options.choices(row, "hair", pooled), studio["candidates"], strict=True):
        assert (
            render["passed"]
            and render["id"] == alt["id"]
            and render["recipe_id"] == fingerprint(alt["row"])
        )
    studies = {s["id"]: s for s in (studio, read("rig-studio"), read("wispy-studio"), read("studio"))}
    expected = {
        c["recipe_id"]
        for key in ("rig", "wispy", "locks-1", "locks-2", "locks-3", "locks-5", "locks-6", "rig-rounds")
        for c in read(key)["candidates"]
        if c["eligible"]
    }
    seen = set()
    scans = {}
    for name, case in cases.items():
        document = read(case["source"])
        item = next(c for c in document["candidates"] if c["id"] == case["choice"])
        rig, ink, verified = case["rig"], case["ink"], case["verified"]
        assert rig["report"] == document["id"] and rig["choice"] == item["id"]
        assert rig["status"] == verified["status"] == "pass"
        assert rig["recipe"] == verified["recipe"] == ink["recipe"] == item["recipe_id"]
        assert rig["parents"] == fingerprint(item["rig"]["parents"])
        assert rig["file"] == verified["file"] == ink["file"]
        assert verified["stage"] == "reopened" and verified["rig"] and not verified["mismatches"]
        assert verified["meshes"] == 323 and set(verified["checks"].values()) == {"pass"}
        assert len(verified["checks"]) == 13
        assert len(verified["views"]) == len(verified["expressions"]) == 6
        assert all(x["expected"] == x["active"] for x in verified["expressions"].values())
        assert all(x["match"]["status"] == "pass" for x in verified["views"].values())
        assert any(
            c["recipe_id"] == item["recipe_id"] and c["passed"]
            for c in studies[verified["reference"]]["candidates"]
        )
        assert ink["id"] == fingerprint({k: v for k, v in ink.items() if k != "id"})
        assert ink["modifiers"] == 179 and ink["tolerances_px"] == [1, 2, 3, 4, 5]
        values = {r["scale"]: r["targets"]["fringe"] for r in ink["runs"]}
        assert set(values) == {0, 0.5, 1, 1.5, 2}
        assert values[0]["mask_sha256"] == item["files"]["fringe.model.png"]
        assert all(len(s["f1"]) == 5 for s in values.values())
        if name in ("base", "half", "wispy", "quarter"):
            assert ink == read("ink-" + name)
        if name in ("base", "half"):
            assert not item["eligible"]
        else:
            assert (
                item["eligible"]
                and rig["count"] == 146
                and rig["parents"] == cases["base"]["rig"]["parents"]
            )
            seen.add(item["recipe_id"])
        scans[name] = values[1]
    assert seen == expected and len(seen) == 8
    valid = [k for k in scans if k not in ("base", "half")]
    assert min(valid, key=lambda k: scans[k]["contour_px"]) == "wispy"
    assert max(valid, key=lambda k: scans[k]["f1"][1]) == "wispy"
    assert sum(scans[k]["f1"][1] > scans["base"]["f1"][1] for k in valid) == 3
    assert all(
        scans[k]["contour_px"] < scans["base"]["contour_px"] and scans[k]["iou"] > scans["base"]["iou"]
        for k in valid
    )
    assert scans["iterated"]["f1"][1] < scans["base"]["f1"][1]
    assert scans["iterated"]["contour_px"] > scans["wispy"]["contour_px"]
    print("Finished series · 10 reopened files, 8 unique eligible corrections, 60 views and 60 expressions")


def tracked_fit():
    """Audit the selected controls, the solver's evidence and the accepted Studio edit."""
    from astra_modeler.fit import decision, scope
    from astra_modeler.spec import fingerprint
    from astra_modeler.studio import options

    trial = read("flow")
    plan = read("flow-plan")
    studio = read("flow-studio")
    for obj in (trial, plan, studio):
        assert obj["id"] == fingerprint({k: v for k, v in obj.items() if k != "id"})
    row = json.loads((ROOT / "examples/inputs/character/courier.json").read_text(encoding="utf-8"))[
        "character"
    ][0]
    assert fingerprint(row) == trial["source"] == plan["source"] == studio["source"]
    assert trial["stamp"] == fingerprint([trial["frames"], trial["guide"], trial["targets"]])
    assert trial["solver"] == "contour_flow" and trial["backend"]["name"] == "opencv"
    locks = trial["selected_locks"]
    assert locks == scope.subset(trial["guide"], locks) == ["Crest", "Wispy"]
    base, full, half, quarter = trial["candidates"]
    tracked = base["targets"]["fringe"]
    assert {k: v["method"] for k, v in tracked["flow"].items()} == {
        "Crest": "lucas_kanade",
        "Wispy": "normal",
    }
    assert all(t["tracks"] >= t["inliers"] >= 3 for t in tracked["flow"].values())
    assert {"missing", "outside"} == {d["kind"] for d in tracked["defects"]}
    assert base["recipe_id"] == trial["source"]
    for item in (full, half, quarter):
        scope.validate_patch(item["patch"], locks)
        assert fingerprint(options.proposed(row, "hair", item["patch"])) == item["recipe_id"]
        assert item["blocked"] == decision.blocked(
            SimpleNamespace(**trial), item["targets"], dict(checks=item["checks"])
        )
        replay = {
            k: v
            for k, v in item.items()
            if k not in ("eligible", "reasons", "comparisons", "stability", "rig_delta")
        }
        decision.evaluate(SimpleNamespace(**trial), base, base, replay)
        assert replay == item
    assert full["reasons"] == half["reasons"] == ["rig_hierarchy_changed"]
    assert quarter["eligible"] and quarter["stability"]["passes"] == quarter["stability"]["total"] == 9
    assert quarter["rig"] == base["rig"] and len(base["rig"]["parents"]) == 146
    assert decision.plan(trial) == plan
    assert [c["id"] for c in plan["candidates"]] == ["r1-quarter"]
    for item, render in zip((base, quarter), studio["candidates"], strict=True):
        assert render["passed"] and render["id"] == item["id"] and render["recipe_id"] == item["recipe_id"]
    print("Contour tracking · two selected locks, three decisions, one guarded Studio candidate")


def finished_fit():
    """Check measurable improvements and a regression caught only after the outline."""
    from astra_modeler.fit import outcome
    from astra_modeler.spec import fingerprint

    def same_measurement(recorded, candidate):
        # Independent OpenCV runs can differ in the last bits of the distance mean.
        measured = outcome.values(candidate)
        assert abs(recorded["contour_px"] - measured["contour_px"]) < 1e-7
        measured["contour_px"] = recorded["contour_px"]
        assert measured == recorded

    prior = read("flow-before")
    for source, name in (("flow", "flow-before"), ("flow", "flow-finish"), ("rig", "reversed-finish")):
        study, result = read(source), read(name)
        first = study["candidates"][0]
        baseline = result["baseline_stage"]
        picked = next(c for c in study["candidates"] if c["id"] == (result["candidate"] or "base"))
        assert result["source"] == picked["recipe_id"] and study["stamp"] == result["stamp"]
        stage = result["stage"]
        planned = {"count": 146, "parents": fingerprint(picked["rig"]["parents"])}
        assert stage["rigs"] == [planned] and stage["ink"]["count"] == 179
        assert outcome.context_flags(stage, baseline, planned) == result["context_warnings"] == []
        if baseline:
            assert result["candidate"] == "r1-quarter" and result["reports"]["study"] == study["id"]
        if name == "flow-finish":
            assert (
                baseline == prior["stage"] and prior["reports"]["recipe"] == result["reports"]["original"]
            )
            assert prior["reports"]["finished"] == result["reports"]["baseline"]
        assert set(result["targets"]) == set(first["targets"])
        for key, scores in result["targets"].items():
            recipe, surface = scores["recipe"], scores["finished"]
            original, before = scores["original"], scores["baseline"]
            if baseline:
                same_measurement(original, first["targets"][key])
            if name == "flow-finish":
                assert before == prior["targets"][key]["finished"]
            same_measurement(recipe, picked["targets"][key])
            assert scores["before_gain"] == outcome.gains(original, recipe)
            assert scores["after_gain"] == outcome.gains(before or recipe, surface)
            assert scores["finish_effect"] == outcome.gains(recipe, surface)
            assert scores["ink_effect"] == outcome.gains(scores["without_ink"], surface)
            assert scores["issues"] == outcome.findings(
                scores,
                before or recipe,
                surface,
                scores["before_gain"],
                scores["after_gain"],
                study["limits"],
            )
        if name in ("flow-before", "flow-finish"):
            directions = result["angles"]
            assert len(directions) == 12
            assert len({(v["yaw"], v["pitch"], v["side"]) for v in directions}) == 12
            for v in directions:
                assert 0 <= v["visible"] <= v["bare"]
                assert v["ratio"] == (round(v["visible"] / v["bare"], 6) if v["bare"] >= 24 else None)
                assert sum(v["blocked"].values()) <= v["bare"] - v["visible"]
            if name == "flow-finish":
                for old, now in zip(prior["angles"], directions, strict=True):
                    assert old["ratio"] == now["before"]
            assert any("iris_hidden" in v["issues"] for v in directions)
        raw = {k: v for k, v in result.items() if k not in ("status", "warnings", "advisory", "id")}
        assert outcome.outcome(raw) == result
        fringe = result["targets"]["fringe"]
        if name == "flow-finish":
            assert result["status"] == "clear" and all(
                fringe[field][k] > 0
                for field in ("before_gain", "after_gain")
                for k in ("contour_px", "iou", "f1")
            )
        elif name == "reversed-finish":
            assert result["status"] == "review" and "reversed_f1" in fringe["issues"]
            assert fringe["before_gain"]["f1"] > 0 > fringe["after_gain"]["f1"]
    print("Finished edits · original, unlined and inked metrics, F1 reversal reported")


def viewer(report, kind="Fit", *, version=VERSION, archive=EXT):
    from astra_modeler.spec import fingerprint

    path = DIST / f"Astra-{version}-{kind}-ja.html"
    text = path.read_text(encoding="utf-8")
    with zipfile.ZipFile(archive) as z:
        start, end = z.read("fit/viewer.html").decode("utf-8").split("/*DATA*/")
    assert text.startswith(start) and text.endswith(end)
    payload = json.loads(text[len(start) : -len(end)])
    if kind == "Finish":
        pair = payload["report"]
        assert pair["id"] == fingerprint({k: v for k, v in pair.items() if k != "id"})
        assert pair["recheck"] == report
        assert [entry["id"] for entry in pair["inputs"]] == [
            report["reports"][k] for k in ("baseline", "finished")
        ]
        report = pair
    assert payload["report"] == report
    assert not any(tag in text for tag in ('src="http', "/workspace/", "OPENAI_API_KEY"))

    def check(value, expected):
        assert value.startswith("data:image/png;base64,")
        image = base64.b64decode(value.split(",", 1)[1], validate=True)
        assert image.startswith(b"\x89PNG\r\n\x1a\n") and hashlib.sha256(image).hexdigest() == expected

    base = report["candidates"][0]["files"]
    for ref in report["frames"]:
        check(payload["crops"][ref], base[ref + ".crop.png"])
    for t, assets in zip(report["targets"], payload["targets"], strict=True):
        for k in ("ref", "mask", "valid"):
            check(assets[k], base[t["id"] + "." + k + ".png"])
    for item, assets in zip(report["candidates"], payload["candidates"], strict=True):
        files = item["files"]
        pieces = json.dumps(assets["pieces"], ensure_ascii=False, indent=2) + "\n"
        assert hashlib.sha256(pieces.encode()).hexdigest() == files["pieces.json"]
        for ref in report["frames"]:
            check(assets["previews"][ref], files[ref + ".preview.png"])
            check(assets["ids"][ref], files[ref + ".ids.png"])
        for t, image in zip(report["targets"], assets["models"], strict=True):
            check(image, files[t["id"] + ".model.png"])
    if kind == "Fit" and version == VERSION:
        picker(report, payload)
    print(f"Lyra · offline {kind} viewer, embedded report and image hashes")


def exhaustive_shifts():
    """Recompute archived (at most three-view) evidence with an independent scalar enumeration.

    The current Blender implementation is checked against this same oracle by
    tests/turn/stability.py. The offline archive check must also work without NumPy.
    """
    from astra_modeler.fit import decision

    spec = spec_from_file_location("shift_reference", ROOT / "tests/turn/stability.py")
    reference = module_from_spec(spec)
    spec.loader.exec_module(reference)
    batched = decision.stability

    def replay(guide, earlier, item):
        assert len({t["ref"] for t in guide.targets if t["role"] != "report"}) <= 3
        result = reference.brute(guide, earlier, item)
        if find_spec("numpy") is not None:
            assert batched(guide, earlier, item) == result
        return result

    return patch.object(decision, "stability", replay)


@exhaustive_shifts()
def check_fit():
    if not __debug__:
        sys.exit("Run without Python optimization flags")
    packages()
    experiments()
    study(protected=False)
    current = study(protected=True)
    reopened(current)
    single_lock(current)
    rounds(current)
    finish_series()
    tracked_fit()
    finished_fit()
    viewer(current)
    viewer(read("flow"), "Flow")
    viewer(read("flow-finish"), "Finish")


if __name__ == "__main__":
    check_fit()
