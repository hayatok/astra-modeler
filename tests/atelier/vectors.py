# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise paired paths, negative cases, the native UI and fitted mounts in Blender."""

import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import astra_modeler
from astra_modeler.atelier import audit, diagram, groom, guides, insignia, references, ui, vector
from astra_modeler.atelier.hair import Layout
from astra_modeler.atelier.settings import resolve
from astra_modeler.spec import read

ART = ROOT / "examples" / "atelier"
MOON = ART / "moon.svg"
WAVES = ART / "yura-locks.svg"
MOUNTS = ("chest", "hair.L", "boot.L", "boot.R")


def bad(f, *args, reason="", **kw):
    try:
        f(*args, **kw)
    except ValueError as e:
        assert reason.lower() in str(e).lower(), str(e)
        return
    raise AssertionError("Accepted invalid design: " + f.__name__)


def paths(folder):
    assert len(vector.path("M1 1 q1 2 3 4t2 2 C0 1 2 3 4 5 S4 3 2 1 h-4 V0")) == 6
    for d in (
        "M4",
        "m1,2 C1 2 3 -",
        "M 1,3 A2 2 30 1 0 80 30",
        "M0 1 M2 3",
        "M0 0 L1e+999 2",
        "M0 0 L1 1 Z",
        "M 0 0 # L1 1",
    ):
        bad(vector.path, d)
    source = folder / "curves.svg"
    for character in ("nagi", "rei", "sora", "mei", "yura"):
        cfg = resolve(read(ART / (character + ".json")))
        if character == "yura":
            cfg, summary = groom.apply(cfg, WAVES)
            assert len(summary["added"]) == 14 and not summary["edited"]
            assert len(cfg["locks"]["Orbit"]) == 17 and len(cfg["locks"]["OceanL"]) == 17
            assert cfg["lock_style"]["OceanL"]["detail"] == 3
            assert cfg["lock_style"]["Orbit"]["weave"] == 7
            bad(resolve, {**cfg, "lock_style": {"Orbit": {"weave": 17}}})
            scene = bpy.context.scene
            editable = guides.make(bpy.context, cfg)
            obj = next(o for o in editable.objects if o.get(guides.KEY) == "Orbit")
            assert obj["weave"] == 7
            obj["weave"] = 9
            edited = guides.read(editable)
            assert edited["lock_style"]["Orbit"]["weave"] == 9 and edited["locks"] == cfg["locks"]
            bpy.context.window.scene = scene
            bpy.data.scenes.remove(editable)
        plan = Layout(cfg)
        source.write_text(groom.sheet(plan, cfg["name"]), encoding="utf8")
        clean, stats = groom.apply(cfg, source)
        assert clean == cfg and not stats["edited"] and not stats["added"]
        assert stats["source_plan"] == stats["plan_id"]
        key = next(iter(plan.paths))
        tree = ET.parse(source)

        def move(view, dx, dy):
            el = tree.find(f".//*[@id='{view}-{key}']")
            rows = el.get("d").split(" L")
            a, b = map(float, rows[1].split(","))
            rows[1] = f"{a + dx},{b + dy}"
            el.set("d", " L".join(rows))
            tree.write(source, encoding="utf-8")

        move("front", 1.5, 0.66)
        updated, stats = groom.apply(cfg, source)
        assert stats["edited"] == [key] and not stats["added"]
        expected = np.array(plan.paths[key])
        expected[1, 0] += 1.5
        expected[1, 2] += 0.66
        np.testing.assert_allclose(updated["locks"][key], expected, atol=1e-5, rtol=0)
        bad(groom.apply, updated, source, reason="different hair plan")
        move("profile", -2, -1.4)
        bad(groom.apply, cfg, source, reason=key)
        move("profile", 0, 2.06)
        both, _ = groom.apply(cfg, source)
        expected[1, 1] -= 2
        np.testing.assert_allclose(both["locks"][key], expected, atol=1.0e-5, rtol=0)
    cfg = resolve({})
    for child in (
        '<path id="front-Solo" d="M1,1 L2,2 L3,4"/>',
        '<path id="front-A" d="M1,2 Q2,2 4,4"/><path id="profile-A" d="M0,2 Q-2,2 -4,4"/>',
        '<path id="front-B" d="M0,1 L3 4" transform="rotate(45)"/>',
        '<path id="front-C"/><path id="front-C"/>',
        '<path id="front-a:b"/>',
        '<g id="front" transform="scale(0)"/>',
    ):
        source.write_text("<svg>" + child + "</svg>", encoding="utf-8")
        bad(groom.apply, cfg, source)


def shared_chain():
    from astra_modeler.atelier.assembly import Character
    from astra_modeler.atelier.rig import Plan

    cfg, _ = groom.apply(resolve(read(ART / "yura.json")), WAVES)
    cfg["lock_style"]["Orbit"]["segments"] = 4
    figure = Character(cfg)
    plan = Plan(figure)
    bones, weights = plan.assigned["Hair.Orbit"]
    assert len(bones) == 5 and len(np.unique(weights, axis=0)) > 12
    for strand in (1, 2):
        other, groups = plan.assigned[f"Hair.Orbit.Plait{strand}"]
        assert bones == other
        np.testing.assert_array_equal(weights, groups)
    # A nonzero radius at the root, a single point at the tip.
    assert np.ptp(weights[:-1].reshape(-1, 14, 5), axis=1).max() < 1.0e-8


def handoff(folder):
    base = resolve(read(ART / "yura.json"))
    cfg, _ = groom.apply(base, WAVES)
    cfg["emblem"] = insignia.read(MOON, MOUNTS, 0.98)
    plan = diagram.write(folder, cfg, planning=True)
    brief = read(folder / "handoff.json")
    assert brief["emblem"] == "emblem.svg"
    sight = brief["eye_clearance"]
    assert not sight["excluded"]
    proposal = sight["option"]
    assert proposal["leader"] == "Center" and set(proposal["updated"]) == {"Center", "TipCenter"}
    variation = resolve(read(folder / proposal["file"]))
    assert Layout(variation).description()["plan_id"] == proposal["plan_id"]
    assert Layout(cfg).description() == plan
    assert {**cfg, "locks": {**cfg["locks"], "Center": proposal["updated"]["Center"]}} == variation
    assert "TipCenter" not in variation["locks"]
    assert cfg["locks"]["Center"][:2] == variation["locks"]["Center"][:2]
    assert sight["predicted"]["-35"]["R"]["fraction"] > 0.26
    assert proposal["after"]["-35"]["R"]["fraction"] < 0.06
    for yaw, views in proposal["after"].items():
        assert all(
            row["fraction"] <= sight["predicted"][yaw][side]["fraction"] + 0.01
            for side, row in views.items()
        )

    assert insignia.read(folder / "emblem.svg", MOUNTS, 0.98) == cfg["emblem"]
    (roots,) = brief["reference_requests"]
    assert roots["id"] == "roots" and "lock_style.Orbit.weave" in roots["controls"]
    none = references.ask(cfg, plan, {})
    assert [r["id"] for r in none] == ["roots", "side", "back"]
    views = dict.fromkeys(("front", "side", "back"), {})
    review = references.ask(cfg, plan, {}, dict(views=views))
    assert [r["id"] for r in review] == ["roots", "emblem", "garment"]
    blocked = {"iris_covered": {"0": {"L": {"fraction": 0.31}}}}
    hidden = references.ask(cfg, plan, {"poses": {"current": {"hair": blocked}}})
    assert hidden[0]["id"] == "fringe" and "hair.clearance" in hidden[0]["controls"]
    assert "追加資料" in (folder / "index.html").read_text(encoding="utf-8")


def badges(folder):
    svg = folder / "test.svg"
    expected = insignia.read(MOON, MOUNTS)
    assert resolve({"emblem": expected})["emblem"] == expected
    assert len(expected["paths"]) == 2 and expected["sites"] == list(MOUNTS)
    for field, value in (
        ("scale", 0),
        ("scale", True),
        ("sites", []),
        ("sites", ["hair"]),
        ("sites", ["chest"] * 2),
        ("paths", []),
        ("paths", expected["paths"] * 5),
        ("viewBox", [0, 0, 0, 5]),
    ):
        bad(insignia.validate, {**expected, field: value})
    for text in (
        "<x>",
        "<svg><script/></svg>",
        '<svg onload="bad()"/>',
        '<svg><path style="fill:none"/></svg>',
        '<svg><image href="a.png"/></svg>',
        '<!DOCTYPE file [<!ENTITY x "text">]><svg/>',
        '<svg><path fill="url(file)"/></svg>',
        "<svg><g><svg/></g></svg>",
        "<svg><path/></svg>" + " " * 1048577,
    ):
        svg.write_text(text, encoding="utf-8")
        bad(vector.document, svg)
    for bad_path in (
        "M10 10L70 70L70 10L10 70Z",
        "M1 1L3 1L5 1Z",
        "M10 10H90V70H10",
        "M10 10H90V70H10M15 15Z",
        "M10 10H190V70H10Z",
        "M10 10H90V10H10Z",
    ):
        svg.write_text(f'<svg viewBox="0 0 100 100"><path d="{bad_path}"/></svg>', encoding="utf-8")
        bad(insignia.read, svg)
    svg.write_text(
        '<svg viewBox="0 0 100 100"><path fill="#a8a1ff" d="M20 20h60v60h-60Z"/></svg>', encoding="utf-8"
    )
    assert insignia.read(svg)["paths"][0]["fill"] == "#a8a1ff"


def native():
    ctx = bpy.context

    def run(key):
        assert bpy.ops.astra.atelier(action=key) == {"FINISHED"}, key

    s = ctx.scene.astra_builder
    s.file = str(ART / "yura.json")
    run("load")
    s.strands = str(WAVES)
    run("strand_import")
    s.emblem = str(MOON)
    s.mounts = set(MOUNTS)
    run("emblem_import")
    cfg = ui.draft(s)
    assert cfg["emblem"] == insignia.read(MOON, MOUNTS)
    s.emblem = ""
    s.emblem_size = 0.98
    assert ui.draft(s)["emblem"]["scale"] == 0.98
    s.emblem_size = 1.0
    s.finish_occlusion = 0.0
    assert "Brook2" in cfg["locks"] and cfg["outfit"]["sleeve"] == "bolero"
    run("build")
    result = audit.inspect(ctx)
    assert result["passed"] and not result["review"], (result["errors"], result["review"])
    for state in result["poses"].values():
        assert state["checked_posts"] == 8 and not state["separated"]
    _, parts = audit.members(ctx.scene)
    for key in ("Uniform.Bolero", "Shorts.Pants", "Hair.Emblem.L.0.Plate", "Uniform.Pin.Emblem.1.Plate"):
        check = audit.connectivity(parts[key].data)
        assert check["components"] == 1 and not check["bad_edges"] and not check["bad_vertices"]
        assert check["volume_m3"] > 0, key
    for stem in ("Hair.Orbit", "Hair.Orbit.Plait1", "Hair.Orbit.Plait2"):
        assert stem in parts and audit.connectivity(parts[stem].data)["bad_edges"] == 0
    # Prove the post check runs on actual meshes, not from the recipe.
    parts["Hair.Emblem.L.0.Plate"].location.x += 1
    ctx.view_layer.update()
    broken = audit.inspect(ctx, poses=False)
    assert "current.mounts" in broken["review"]
    run("emblem_remove")
    assert "emblem" not in ui.draft(ctx.scene.astra_builder)
    print("SVG UI PASS", result["meshes"], "meshes,", result["triangles"], "triangles, 8 physical posts")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        paths(Path(temp))
        badges(Path(temp))
        handoff(Path(temp))
    shared_chain()
    print("SVG PATHS PASS", flush=True)
    astra_modeler.register()
    try:
        native()
    finally:
        astra_modeler.unregister()
