# SPDX-License-Identifier: GPL-3.0-or-later
"""Run in background Blender. Cover evidence, locks, selective fitting and guide recovery."""

import json
import sys
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from astra_modeler.atelier import balance, measure, portrait, trace
from astra_modeler.atelier.face import Face
from astra_modeler.atelier.settings import FEATURES, LIMITS, resolve
from astra_modeler.spec import read

ART = ROOT / "examples/portraits"


def rejected(func, *args):
    try:
        func(*args)
    except ValueError:
        return
    raise AssertionError(str(func))


def test():
    registry = [k for keys in FEATURES.values() for k in keys]
    assert len(set(registry)) == len(registry) and set(registry) == set(LIMITS["face"])
    page = (ROOT / "astra_modeler/atelier/guide.html").read_text(encoding="utf-8")
    assert all("'" + key + "'" in page for key in portrait.DETAIL)
    seed = resolve(read(ART / "Sumire.json"))
    guide = measure.guide(read(ART / "Sumire-guide.json"))
    original = deepcopy(guide)
    result, evidence = trace.augment(guide, ART / "Sumire.png")
    assert guide == original
    sample = result["portrait"]["sampled"]
    assert "irisIn.R" in sample and "glint.L" in sample and "upperIn.R" in sample
    assert not set(sample).intersection(guide["portrait"]["marks"])
    assert not any(k.startswith("brow") for k in sample)
    retry, meta = trace.augment(result, ART / "Sumire.png")
    assert retry == result and not meta["added"]
    for key in ("upperIn.R", "glint.L"):
        g = deepcopy(result["portrait"])
        g["sampled"].append(key)
        rejected(portrait.validate, g)
    g = deepcopy(result["portrait"])
    g["sampled"] = ["nose.L"]
    rejected(portrait.validate, g)
    replay = deepcopy(guide)
    replay["portrait"]["marks"].update({"pupil.L": [3, 8], "pupil.R": [45, 8]})
    replay, e2 = trace.augment(replay, ART / "Sumire.png")
    assert evidence == e2
    a, first = measure.solve(seed, result, apply=True)
    b, second = measure.solve(seed, replay, apply=True)
    r = first["portrait"]
    assert a == b and r["camera"] == second["portrait"]["camera"]
    assert abs(r["camera"]["pitch"]) < 1e-6 and abs(r["camera"]["yaw"]) < 1e-6
    rows = r["proposal"]["intervals"]
    assert not r["holdout"] or any(row["uses_holdout"] for row in rows)
    assert any(row["uses_sample"] for row in rows)
    assert {row["id"] for row in rows} >= {"rise", "line", "mouth", "inset", "brow_rise"}
    registered = measure.registered(result, first)
    manually = deepcopy(registered)
    manually["portrait"]["marks"]["brow.R"][1] += 5
    manual, meta = measure.solve(a, measure.face_only(manually, ["eyebrows"]), apply=True)
    assert manual["body"] == seed["body"] and meta["portrait"]["camera"] == r["camera"]
    diff = {k for k in LIMITS["face"] if manual["face"][k] != a["face"][k]}
    assert diff and diff <= set(FEATURES["eyebrows"])
    locked = deepcopy(manually)
    locked["portrait"]["adjust"] = ["lash"]
    rejected(measure.face_only, locked, ["eyebrows"])
    assert measure.face_only(locked, ["eyelids"])["portrait"]["adjust"] == ["lash"]
    shion = measure.guide(read(ART / "Shion-guide.json"))
    _, narrow = trace.augment(shion, ART / "Shion.png", brows=True)
    assert "browTop.L" in narrow["added"] and not any(k.startswith("irisIn") for k in narrow["added"])
    empty = np.full((887, 887, 3), 255, dtype=np.uint8)
    assert trace.detect(empty, guide["portrait"])[0] == {}
    assert trace.detect(empty, {**guide["portrait"], "yaw": 30})[1].get("portrait")
    rejected(trace.detect, empty[:, :45], guide["portrait"])
    p = seed["face"]
    face = Face(None, p)
    up = Face(None, {**p, "brow_hook": 2.5})
    assert up.brow_row(-1) < face.brow_row(-1) - 2 and up.brow_row(0) == face.brow_row(0)
    d = balance.compare(
        {"marks": {"lip": [0, 0], "open": [-1, 0]}, "check": []},
        {"lip": [0, 0], "open": [-4, 0]},
        {"roll": 90},
    )
    assert d[0]["delta_px"] == 3
    with TemporaryDirectory() as folder:
        r["tracing"] = evidence
        portrait.save_study(Path(folder), result, first)
        text = (Path(folder) / "face-guide.html").read_text(encoding="utf-8")
        assert "const preset=null;" not in text and str(ART) not in text
        assert read(Path(folder) / "trace.json") == evidence
        assert json.loads(text.split("const preset=", 1)[1].split(";\n", 1)[0])["guide"] == registered
    print(
        "PASS",
        bpy.app.version_string,
        len(registry),
        "controls,",
        len(sample),
        "new points. Protected eyes, isolated fit, bounds, no double sampling.",
    )


if __name__ == "__main__":
    test()
