# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with python -S. Every negative CLI example must fail before starting Blender."""

import json
import os
import subprocess
import sys
import tempfile
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from astra_modeler import api
from astra_modeler.atelier.budget import declared
from astra_modeler.atelier.landmarks import guide
from astra_modeler.atelier.options import expression_mix, status
from astra_modeler.atelier.settings import resolve
from astra_modeler.spec import InputError, read

SAMPLE = ROOT / "examples/v15"
PACK = SAMPLE / "concert.json"
RECIPE = SAMPLE / "singer.json"
GUIDE = SAMPLE / "guide.json"


def cli(*args, error=None):
    task = subprocess.run(
        [sys.executable, "-S", str(ROOT / "astra_modeler/agent.py"), *map(str, args)],
        env={**os.environ, "BLENDER": str(SAMPLE / "no-blender")},
        capture_output=True,
        encoding="utf-8",
    )
    if error:
        assert task.returncode == 2 and not task.stdout, task
        data = json.loads(task.stderr)
        assert data["ok"] is False and data["error"]["code"] == error, data
        return data["error"]
    assert task.returncode == 0 and not task.stderr, task
    return json.loads(task.stdout)


def rejects(fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except ValueError as exc:
        return exc
    raise AssertionError("Unexpected acceptance")


def full():
    rows = [[0, 20, 42, 2, 1], [4, 40, 58, 2, 2], [8, 52, 70, 0, 0]]
    return dict(
        hair=dict(style="free"),
        locks={f"S{k}": rows for k in range(160)},
        lock_style={
            f"S{k}": dict(segments=4, zone="back", rank="primary")
            if k < 20
            else dict(follow=f"S{k % 20}", zone="back", rank="accent", follow_range=[0.15, 0.98])
            for k in range(160)
        },
    )


def test():
    assert "numpy" not in sys.modules and "bpy" not in sys.modules
    pack = read(PACK)
    recipe = resolve(read(RECIPE), preflight=True)
    result = cli("doctor", "--recipe", RECIPE, "--guide", GUIDE, "--extension", PACK)
    assert result["blender"] is None and not result["blender_started"]
    assert len(result["channels"]) == 12 and result["required"] == recipe["extensions"]
    assert result["hair_budget"]["remaining"] == dict(paths=159, extra_bones=80)
    missing = cli("atelier", "--recipe", RECIPE, "-o", "never-build", error="missing_extension")
    assert missing["extension"] == "concert" and missing["required"] == recipe["extensions"][0]
    registry = api.Registry()
    ref = registry.register(pack)
    assert registry.select({}) == []
    ref["id"] = "changed"
    pack["expressions"]["Vowel.A"]["mouth"] = 0
    assert registry.select(recipe)[0][1] == read(PACK)
    assert registry.registered == recipe["extensions"]
    cli("atelier", "--samples", "four", "-o", "never-build", error="invalid_arguments")
    with tempfile.TemporaryDirectory() as directory:
        stage = Path(directory) / "project"
        assert registry.save(recipe, stage) == recipe["extensions"]
        assert api.Registry().load(stage / "concert.json") == recipe["extensions"][0]
        try:
            registry.save(recipe, stage)
        except FileExistsError:
            pass
        else:
            raise AssertionError("Existing extension directory overwritten")
        empty = stage / "empty.json"
        empty.write_text("{}", encoding="utf-8")
        unused = cli("doctor", "--recipe", empty, "--extension", PACK, error="unused_extension")
        assert unused["unused"] == ["concert"]
    rejects(registry.register, pack)
    for field, wrong, code in [
        ("version", "0.9.0", "extension_version"),
        ("sha256", "0" * 64, "extension_content"),
    ]:
        bad = deepcopy(recipe)
        bad["extensions"][0][field] = wrong
        error = rejects(registry.select, bad)
        assert isinstance(error, InputError) and error.issue["code"] == code
    for bad in [
        {"path": "evil.py"},
        {"run": "import bpy"},
        {"garments": []},
        {"id": "../pack"},
        {"id": "CON.x"},
        {"version": "latest"},
        {"expressions": {"Joy": {"mouth": 1}}},
        {"expressions": {"Extra": {"mouth": True}}},
    ]:
        rejects(api.Registry().register, {**pack, **bad})
    for bad in (
        {"Vowel.A": 1, "Joy": 0.3},
        {"Look.R": 1, "Look.L": 0.5},
        {"XYZ": 0.2},
        {"Blink": float("nan")},
    ):
        rejects(expression_mix, bad, result["channels"])
    for bad in (
        {"faces": [[0, 2, 9999]]},
        {"weights": [{}]},
        {"weights": [{"Head": 0.1}] * 6},
        {"vertices": [[0, 0, 1]]},
    ):
        garment = {**pack["garments"]["Gem.R"], **bad}
        rejects(api.extension, "Custom", "1.0.0", garments={"Gem": garment})
    g = read(GUIDE)
    for change in (
        {"gaze": "fit"},
        {"protect": {"confirmed": False, "tolerances_px": {"lip": 2}}},
        {"protect": {"confirmed": True, "tolerances_px": {"upperIn.R": 1}}},
    ):
        rejects(guide, {**g, "portrait": {**g["portrait"], **change}})
    del g["portrait"]["camera"]
    rejects(guide, g)
    assert status([], ["warning"] * 11) == dict(
        overall="needs_review",
        technical="passed",
        review="required",
        visual="pending",
        error_count=0,
        review_count=11,
    )
    assert status(["binding"], [])["overall"] == "failed" and status([], [])["overall"] == "visual_pending"
    cfg = full()
    assert declared(resolve(cfg))["remaining"] == dict(paths=0, extra_bones=0)
    for bad in [
        {"follow": "S21"},
        {"follow": "S157"},
        {"follow": "S1", "segments": 1},
        {"follow_range": [0.4, 0.7]},
        {"follow": "S1", "follow_range": [1, 0]},
    ]:
        other = deepcopy(cfg)
        other["lock_style"]["S21"] = bad
        rejects(resolve, other)
    too_many = deepcopy(cfg)
    too_many["lock_style"]["S21"] = dict(segments=1)
    assert rejects(resolve, too_many).issue["budget"]["over"] == dict(extra_bones=1)
    too_many["locks"]["Other"] = cfg["locks"]["S1"]
    assert rejects(resolve, too_many).issue["budget"]["over"]["paths"] == 1
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)
        cli("doctor", "-o", path, error="output_exists")
        cli("atelier", "--recipe", path / "missing.json", "-o", path / "out", error="missing_file")
        cli(
            "atelier",
            "--recipe",
            RECIPE,
            "--extension",
            PACK,
            "--expression",
            "unknown=.4",
            "-o",
            path / "out",
            error="invalid_input",
        )
        raw = read(RECIPE)
        raw["locks"]["Ripple"][2][3] = "2px"
        f = path / "毛束.json"
        f.write_text(json.dumps(raw), encoding="utf-8-sig")
        err = cli("atelier", "--recipe", f, "-o", path / "out", error="lock_point")
        assert (err["lock"], err["point"], err["index"], err["field"], err["actual_type"]) == (
            "Ripple",
            3,
            2,
            "half_width",
            "str",
        )
        assert err["budget"]["remaining"]["paths"] == 159 and not (path / "out").exists()
    print("PREFLIGHT PASS", result["version"], "12 channels, 160 paths, 80 extra bones, 140 followers")


if __name__ == "__main__":
    assert __debug__
    test()
