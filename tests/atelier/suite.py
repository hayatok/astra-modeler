# SPDX-License-Identifier: GPL-3.0-or-later
"""Public input, fitting, authoring, non-destructive review and negative checks.

Run in a clean Blender process with --factory-startup --disable-autoexec.
"""

import json
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import astra_modeler
from astra_modeler import i18n
from astra_modeler.atelier import (
    audit,
    brush,
    diagram,
    game,
    guides,
    measure,
    pick,
    pose,
    review,
    stage,
    ui,
)
from astra_modeler.atelier.face import EXPRESSIONS
from astra_modeler.atelier.geometry import Proportions
from astra_modeler.atelier.hair import Layout
from astra_modeler.atelier.settings import CHOICES, LIMITS, resolve
from astra_modeler.spec import fingerprint, read

EXAMPLES = ROOT / "examples" / "atelier"
CTX = bpy.context


def rejects(f, *a, contains="", **kw):
    try:
        f(*a, **kw)
    except ValueError as err:
        assert contains.lower() in str(err).lower(), (f, str(err))
    else:
        raise AssertionError(f"Invalid input accepted by {f.__name__}")


def validate():
    assert len(stage.SHOTS) == 19
    base = resolve({})
    assert resolve(base) == base
    for name in ("nagi", "rei", "sora", "mei"):
        c = resolve(read(EXAMPLES / (name + ".json")))
        assert resolve(c) == c
        source = Layout(c)
        plan = source.description()
        assert len(source.records) == sum(plan["counts"].values()) == len(source.paths) > 20
        assert plan == Layout(json.loads(json.dumps(c))).description()
        assert plan["format"] == "astra-hair-1" and len(plan["plan_id"]) == 64
        svg = ET.fromstring(diagram.graphic(source, c["name"]))
        assert len(svg.findall(".//*[@data-plane]")) == 4
        if name == "mei":
            assert set(source.records) == set(c["locks"])
            assert plan["counts"]["primary"] == 15 and len(source.records) == 43
            continue
        g = measure.guide(read(EXAMPLES / (name + "-guide.json")))
        initial = fingerprint(c)
        check, dry = measure.solve(c, g)
        assert c == check and not dry["applied"]
        new, fit = measure.solve(c, g, apply=True)
        assert fit["proposal"] == dry["proposal"] and fit["applied"]
        assert fit["before"]["rms_per_1000"] > fit["proposal"]["rms_per_1000"]
        assert not any(k.startswith("back.") for k in fit["before"]["per_mark"])
        assert initial == fingerprint(c) and resolve(new) == new
        other, _ = measure.solve(
            c, {**g, "views": {k: v for k, v in g["views"].items() if k != "back"}}, apply=True
        )
        assert other == new
        fixed, _ = measure.solve(c, {**g, "adjust": ["head"]}, apply=True)
        assert all(fixed["body"][k] == v for k, v in c["body"].items() if k != "head")
        if name == "sora":
            assert new["body"]["knee_offset"] < -2 and new["body"]["hip_offset"] < -2
            assert len(plan["plait_centers"]) == 2
    front = {"crop": [0, 0, 440, 900], "origin": [220, 42, 845]}
    rejects(
        measure.guide,
        dict(format=measure.FORMAT, views=dict(front=front, back=dict(**front, marks={"eye": [20, 125]}))),
    )
    rejects(
        measure.guide,
        dict(format=measure.FORMAT, views=dict(front={**front, "crop": [0, 0, 10000, 30000]})),
    )
    for bad in [
        {"hair": {"part": float("nan")}},
        {"body": {"reach": 1e15}},
        {"body": {"typo": 1}},
        {"format": "other"},
        {"hair": {"style": "free"}},
        {"locks": {"bad.name": []}},
        {"locks": {"Fly": [[0, 1, 2, 3, 4]] * 3}},
        {"hair": {"plaits": 3}},
        {"outfit": {"folds": 10.5}},
        {"light": [0, 0, 0]},
        {"name": "<script>"},
        {"lock_style": {"Absent": {"facing": [0, 0, 1]}}},
        {"sculpt": [{}]},
        {"sculpt": [dict(at=[1, 2, 3], radius=10, delta=[3, 0, 0])]},
    ]:
        rejects(resolve, bad)
    path = [[1, 2, 80, 2, 2], [0, 0, 92, 4, 4], [0, 0, 105, 0, 0]]
    for opt in (dict(facing=[0, 0, 0]), dict(turn=199), dict(rank="bad"), dict(detail=3.1)):
        rejects(resolve, dict(locks={"New": path}, lock_style={"New": opt}))
    rejects(Layout, resolve(dict(locks={"Cap": path})))
    rejects(Layout, resolve(dict(locks={"Bad": [path[0], path[0], path[2]]})))
    g = Layout(resolve({"hair": {"construction": "pattern"}}))
    old = np.array(g.paths["Center"])
    changed = old.copy()
    changed[-1, 0] += 4
    g2 = Layout(resolve({"locks": {"Center": changed.tolist()}}))
    assert g.paths["TipCenter"] != g2.paths["TipCenter"]
    assert g.paths["Sweep"] == g2.paths["Sweep"]
    at = [44, -8, 632]
    points = np.array([at, [-44, -8, 632], [0, 0, 0]], float)
    layer = brush.layers([dict(at=at, delta=[5, 0, 0], radius=50, mirror=True, scope="body")])
    p0 = Proportions(base["body"])
    p1 = Proportions(base["body"], layer)
    edits = (p1.world(points, "leg") - p0.world(points, "leg")) / p0.unit
    assert np.allclose(edits, [[5, 0, 0], [-5, 0, 0], [0, 0, 0]])
    assert np.allclose(p1.world(points, "head"), p0.world(points, "head"))
    print("ATELIER CONTRACT PASS", flush=True)


def run(name):
    assert bpy.ops.astra.atelier(action=name) == {"FINISHED"}, name


def operators(temp):
    scene = CTX.scene
    s = scene.astra_builder
    assert ui.draft(s) == resolve({})
    for group, values in LIMITS.items():
        for k in (*values, *CHOICES.get(group, {})):
            prop = s.bl_rna.properties[group + "_" + k]
            assert prop.translation_context == i18n.ATELIER
            assert (i18n.ATELIER, prop.name) in i18n.strings, (group, k, prop.name)
    s.file = str(EXAMPLES / "nagi.json")
    s.guide = str(EXAMPLES / "nagi-guide.json")
    s.folder = str(temp / "テスト")
    s.drawing = str(EXAMPLES / "Nagi.png")
    s.previous = str(temp / "比較")
    paths = {k: getattr(s, k) for k in ("folder", "drawing", "guide", "previous")}
    run("load")
    assert ui.draft(s)["palette"] == resolve(read(s.file))["palette"]
    run("match")
    run("editor")
    assert (Path(s.last) / "index.html").read_bytes() == (
        ROOT / "astra_modeler/atelier/guide.html"
    ).read_bytes()
    run("diagram")
    assert not read(Path(s.last) / "handoff.json")["generated_mesh"]
    run("guides")
    drawing = CTX.scene
    assert all(getattr(drawing.astra_builder, k) == v for k, v in paths.items())
    assert scene != drawing and all(o.type == "CURVE" for o in drawing.objects)
    before = guides.read(drawing)
    assert before["locks"] == {}
    run("primary")
    assert all(o.get("rank") in (None, "primary") or o.hide_get() for o in drawing.objects)
    run("accent")
    leader = "Wave0" if before["hair"]["construction"] == "contour" else "Center"
    obj = next(o for o in drawing.objects if o.get(guides.KEY) == leader)
    points = obj.data.splines[0].bezier_points
    old = Layout(before).paths[leader]
    points[2].co.x += 0.003
    points[2].radius *= 1.1
    CTX.view_layer.update()
    after = guides.read(drawing)
    assert set(after["locks"]) == {leader}
    moved = after["locks"][leader]
    assert abs(moved[2][0] - old[2][0] - 1.5) < 0.0001
    assert abs(moved[2][3] / old[2][3] - 1.1) < 0.0001
    assert abs(moved[2][4] / old[2][4] - 1.1) < 0.0001
    points[-1].radius = 1
    rejects(guides.read, drawing, contains="radius")
    points[-1].radius = 0
    run("save")
    assert read(Path(drawing.astra_builder.file)) == after
    run("build")
    live = CTX.scene
    assert live not in (drawing, scene) and "Cube" in scene.objects
    assert guides.read(drawing) == after
    info = audit.read_stage(live)
    assert info["settings"] == after
    assert info["hair_plan_id"] == Layout(after).description()["plan_id"]
    assert set(info["cameras"]) == stage.SHOTS.keys()
    s = live.astra_builder
    assert all(getattr(s, k) == v for k, v in paths.items())
    s.shot = "nape"
    run("frame")
    assert live.camera.get("shot") == "nape"
    s.pose = "wave"
    run("pose")
    arm, objects = audit.members(live)
    assert not pick.capture(live)["can_move"]
    posed = np.asarray(arm.pose.bones["UpperArm.R"].matrix_basis).copy()
    run("inspect")
    result = read(Path(s.last) / "audit.json")
    assert result["passed"], result["errors"]
    assert np.allclose(posed, arm.pose.bones["UpperArm.R"].matrix_basis)
    assert result["body"]["components"] == 1 and result["body"]["euler"] == 2
    assert result["body"]["quads"] / result["body"]["faces"] > 0.98
    assert max(r["body_self_pairs"] for r in result["poses"].values()) == 0
    assert result["rig"]["max_influences"] <= 4 and not result["rig"]["preserve_volume"]
    assert not result["poses"]["current"]["hair"]["detached"]
    for expr in EXPRESSIONS:
        pose.expression(arm, {expr: 0.5})
        CTX.view_layer.update()
        assert any(
            abs(o.data.shape_keys.key_blocks[expr].value - 0.5) < 0.001
            for o in objects.values()
            if o.data.shape_keys and expr in o.data.shape_keys.key_blocks
        ), expr
    rejects(pose.expression, arm, {"Joy": 0.9, "Resolve": 0.7})
    run("clear")
    s.pose = "stand"
    run("pose")
    run("recall")
    assert ui.draft(s)["name"] == "Nagi"
    run("export")
    assert (Path(s.last) / "model.glb").read_bytes()[:4] == b"glTF"
    print("ATELIER OPERATORS PASS", flush=True)
    return live


def guards(scene, temp):
    arm, parts = audit.members(scene)
    info = audit.read_stage(scene)
    before = pick.capture(scene)
    assert before["can_move"]
    size = [round(scene.objects[info["cameras"]["front"]]["aspect"] * 800), 800]
    mark = dict(view="front", size=size, at=[168, 566], expect=audit.BODY)
    job = dict(
        format="astra-pins-1",
        capture_id=before["capture_id"],
        recipe_id=fingerprint(info["settings"]),
        pins=[mark],
    )
    report, plan = pick.propose(CTX, info, job)
    assert plan is None and report["selected"][0]["piece"] == audit.BODY
    job["pins"] = [dict(**mark, move=[-5, 0], radius=52, mirror=True, scope="body")]
    report, plan = pick.propose(CTX, info, job)
    assert len(plan["sculpt"]) == 1 and plan["sculpt"][0]["delta"][0] < 0
    rejects(pick.propose, CTX, info, {**job, "recipe_id": "stale"}, contains="recipe")
    rejects(
        pick.propose, CTX, info, {**job, "pins": [{**mark, "expect": "Face.Head"}]}, contains="selected"
    )
    rejects(pick.propose, CTX, info, {**job, "pins": [{**mark, "at": [1, 1]}]}, contains="missed")
    obj = parts[audit.BODY]
    obj.data.vertices[0].co.z += 0.002
    rejects(pick.propose, CTX, info, job, contains="changed")
    pose.set_pose(arm, "bend")
    CTX.view_layer.update()
    rejects(
        pick.propose,
        CTX,
        info,
        {**job, "capture_id": pick.capture(scene)["capture_id"]},
        contains="bind pose",
    )
    pose.set_pose(arm, "stand")
    CTX.view_layer.update()
    camera = scene.camera
    prior = (
        scene.render.filepath,
        scene.render.resolution_x,
        scene.render.resolution_percentage,
        scene.cycles.samples,
    )

    def fail(*args):
        raise ValueError("deliberate abort")

    with patch("astra_modeler.surface.stage.render", fail):
        rejects(review.current, CTX, temp, ["front"], contains="abort")
    assert scene.camera == camera and prior == (
        scene.render.filepath,
        scene.render.resolution_x,
        scene.render.resolution_percentage,
        scene.cycles.samples,
    )
    # Deliberately break a generated binding. The diagnostic and exporter must agree.
    for group in obj.vertex_groups:
        group.remove([0])
    trouble = audit.bindings(arm, parts)
    assert trouble["invalid_weights"][audit.BODY] == 1
    rejects(game.export, scene, temp / "invalid.glb", contains="skinning")
    assert not (temp / "invalid.glb").exists()
    # Disconnected, closed components must fail even with zero boundary edges.
    disconnected = bpy.data.meshes.new("two")
    pts = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], float)
    tris = [[0, 1, 3], [0, 3, 2], [0, 2, 1], [1, 2, 3]]
    disconnected.from_pydata(np.vstack((pts, pts + 2)).tolist(), [], tris + (np.array(tris) + 4).tolist())
    assert audit.connectivity(disconnected)["components"] == 2
    print("ATELIER GUARDS PASS", flush=True)


if __name__ == "__main__":
    validate()
    astra_modeler.register()
    try:
        with tempfile.TemporaryDirectory() as scratch:
            folder = Path(scratch)
            guards(operators(folder), folder)
    finally:
        astra_modeler.unregister()
    assert not hasattr(bpy.context.scene, "astra_builder")
    astra_modeler.register()
    astra_modeler.unregister()
    print("ATELIER SUITE PASS", bpy.app.version_string, flush=True)
