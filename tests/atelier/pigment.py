# SPDX-License-Identifier: GPL-3.0-or-later
"""Regression tests for paint maps, UV separation, clean rebuilds and the belt catch."""

import copy
import sys
import tempfile
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import astra_modeler
from astra_modeler.atelier import accents, audit, fibres, game, iris, pigment, pose, stage, ui
from astra_modeler.atelier.settings import resolve
from astra_modeler.scene import array, local_vertices
from astra_modeler.spec import read

ART = ROOT / "examples" / "atelier"
REI = ART / "rei.json"
INK = "#68317C"


def expect_error(f, *args, message=""):
    try:
        f(*args)
    except ValueError as err:
        assert message.lower() in str(err).lower(), str(err)
        return
    raise AssertionError("The invalid case passed")


def path(key, d, **options):
    data = dict(d=d, fill=INK)
    data["data-chart" if key in pigment.CHARTS else "data-pieces"] = key
    data.update({"data-" + name: value for name, value in options.items()})
    return data


def validate(folder):
    stroke = path("hand", "M130 430h10v12h-10Z")
    design = pigment.read(ART / "challenge" / "flight.svg")
    assert len(design) >= 20 and "id" in design[0]
    filename = folder / "paint.svg"
    filename.write_text(pigment.sheet(design), encoding="utf-8")
    assert pigment.read(filename) == design
    for change in [
        dict(id='" onclick="'),
        dict(transform="translate(2,0)"),
        dict(d="M120 420L123 421Z"),
        dict(d="M0 0H5000V155Z"),
        dict(d="M129 430h2v8"),
        dict(d=None),
        dict(fill=[]),
        dict(fill="url(abc)"),
        {"fill-opacity": "nan"},
        {"fill-opacity": []},
        {"fill-opacity": "-2"},
        {"data-side": "front"},
        {"data-pieces": "Body.*"},
        {"data-mirror": "x"},
        {"data-chart": "bad"},
        {"data-effect": "tint"},
        {"onload": "event"},
    ]:
        expect_error(resolve, {"paint": [{**stroke, **change}]})
    expect_error(resolve, {"paint": [stroke], "finish": {"accents": 0}})
    expect_error(resolve, {"paint": [path("seat", "M0 387h4v29h-4Z")]})
    expect_error(resolve, {"paint": [path("Body.*", "M0 100h4v29h-4Z")]})
    expect_error(resolve, {"paint": []})
    expect_error(resolve, {"paint": [stroke] * 97})
    expect_error(resolve, {"paint": [dict(stroke, id="x")] * 2})
    for text in (
        "<svg><script/></svg>",
        "<!DOCTYPE svg><svg/>",
        '<svg viewBox="-250 0 500 1000"><path href="#h"/></svg>',
        '<svg viewBox="-250 0 500 1000"><path onload="f()" /></svg>',
        '<svg viewBox="-250 0 500 1000"><g transform="scale(3)"/></svg>',
    ):
        filename.write_text(text, encoding="utf-8")
        expect_error(pigment.read, filename)
    # Compare the vectorized fill rule to an independent ray crossing test.
    for chart, source, mirror in (
        (accents.TOP, "M1 207Q24 221 7 232T10 241L24 245L1 244Z", True),
        (accents.ARM, "M0 211H110V226H3Z", False),
        (accents.LEG, "M17 571l20 17 -1 13L18 591z", False),
        (accents.HAND, "M125 450H142V470H125Z", False),
    ):
        poly = pigment.contour(source)
        crop, weight = pigment.raster(poly, chart, mirror)
        px = accents.project(poly, chart)
        xy = np.mgrid[crop][::-1].transpose(1, 2, 0).reshape(-1, 2)
        expected = np.zeros(len(xy))
        for x in range(4):
            for y in range(4):
                point = xy + [(x + 0.5) / 4, (y + 0.5) / 4]
                if mirror:
                    point[:, 0] = chart[0] + abs(point[:, 0] - chart[0])
                expected += pigment.inside(point, px) / 16
        np.testing.assert_array_equal(expected, weight.ravel())
    print("PAINT INPUT PASS", flush=True)


def paint_list():
    return [
        path("hand", "M114 418H173V473H114Z"),
        path("leg", "M24 589H64V606H24Z"),
        path("shorts", "M-38 401Q0 421 38 401L38 410Q0 430 -38 410Z"),
        path("seat", "M-39 437H39V445H-39Z"),
        path("forehead", "M0 93H9V97H0Z", mirror="x"),
        path("arm", "M63 195H80V217H63Z"),
        path("bodice", "M12 251H39V280H12Z", mirror="x"),
        path("back", "M-48 210H48V236H-48Z"),
        path("Shorts.Clasp.Catch", "M-70 348H70V390H-70Z", effect="flat"),
        path("Boot.?.Upper", "M-221 702H221V998H-221Z", side="front"),
    ]


def test_operator(context, folder, source):
    cfg = resolve(read(REI))
    state = context.scene.astra_builder
    ui.restore(state, cfg)
    file = folder / "着色の下絵.svg"
    file.write_text(pigment.sheet(source), encoding="utf8")
    state.surface_svg = str(file)
    assert bpy.ops.astra.atelier(action="paint_import") == {"FINISHED"}
    file.unlink()
    painted = ui.draft(state)
    assert painted["paint"] == source
    painted["paint"][0]["fill"] = "#FFFFFF"
    assert ui.draft(state)["paint"] == source
    assert bpy.ops.astra.atelier(action="paint_remove") == {"FINISHED"}
    assert "paint" not in ui.draft(state) and not state.surface_svg
    return cfg


def image(parts):
    node = parts["Body.Skin"].data.materials[0].node_tree.nodes[accents.NAME]
    assert node.image.packed_file
    pixels = np.empty((accents.SIZE, accents.SIZE, 4), np.float32)
    node.image.pixels.foreach_get(pixels.ravel())
    return pixels[::-1, :, :3].copy()


def patches():
    boxes = list(accents.BOXES.values())
    for row in iris.CHARTS.values():
        boxes.append((iris.COLUMN - 94, row - 96, iris.COLUMN + 94, row + 96))
    x, y = fibres.COLUMN, fibres.ROW
    boxes.append((x, y, x + fibres.N * fibres.TILE_WIDTH, y + fibres.TILE_HEIGHT))
    for x, y in (accents.WHITE, accents.SKIN):
        # These UVs are expressed with origin at the top like the other charts.
        u, v = np.array([x, y]) * accents.SIZE
        boxes.append((u - 4, v - 4, u + 4, v + 4))
    for i, (x, y, z, w) in enumerate(boxes):
        assert 0 <= x < z <= 1024 and 0 <= y < w <= 1024
        for a, b, c, d in boxes[:i]:
            assert z <= a or x >= c or w <= b or y >= d, ((x, y, z, w), (a, b, c, d))


def catch(context, arm, parts):
    with audit.surfaces_only(context, parts), audit.restore_pose(context, arm):
        for tick in range(21):
            pose.set_pose(arm, "present", tick / 20)
            context.view_layer.update()
            surface = audit.Surface(parts["Shorts.Clasp.Catch"], context.evaluated_depsgraph_get())
            assert not surface.self_hits() and not surface.zero
            a, b, c = surface.xyz[np.array(surface.tris)].transpose(1, 0, 2)
            assert np.min(np.linalg.norm(np.cross(b - a, c - a), axis=1)) > 1e-9
    print("BELT CATCH PASS 21", flush=True)


def meshes(context, folder):
    strokes = paint_list()
    cfg = test_operator(context, folder, strokes)
    original = context.scene
    before_ids = stage.stage._ids()
    # A miss must fail atomically. There should be no orphan scenes,
    # meshes, actions, images or shaders, and the old scene must stay active.
    for miss, reason in (
        (path("Missing.Piece", "M0 0H9V10H0Z"), "No piece"),
        (path("hand", "M114 405H116V408H114Z"), "mapped area"),
    ):
        expect_error(stage.make, context, {**cfg, "paint": [miss]}, message=reason)
        assert original == context.scene and before_ids == stage.stage._ids()
    plain, _ = stage.make(context, cfg)
    _, old = audit.members(plain)
    clean = copy.deepcopy(cfg)
    painted, data = stage.make(context, {**cfg, "paint": strokes})
    assert clean == cfg
    arm, new = audit.members(painted)
    assert old.keys() == new.keys()
    assert len(data["applied_paint"]) == len(strokes)
    assert all(a.get("mapped_pixels", 1) > 0 for a in data["applied_paint"])
    assert data["settings"]["paint"] == strokes
    changed = set()
    for key, obj in new.items():
        a, b = old[key].data, obj.data
        np.testing.assert_array_equal(local_vertices(a), local_vertices(b))
        np.testing.assert_array_equal(
            array(a.loops, "vertex_index", 1, np.int32), array(b.loops, "vertex_index", 1, np.int32)
        )

        def tint(mesh):
            return array(mesh.color_attributes[pigment.LAYER].data, "color", 4)

        if not np.array_equal(tint(a), tint(b)):
            changed.add(key)
        if key not in accents.CHARTS:
            continue
        u, v = (array(m.uv_layers[accents.LAYER].data, "uv", 2) for m in (a, b))
        _, size, center = accents.polygons(b, pigment.design(obj))
        altered = np.zeros(len(u), bool)
        for chart, selection in accents.regions(key, cfg["outfit"]["style"], center):
            if chart in (accents.HAND, accents.BACK):
                altered |= np.repeat(selection, size)
        np.testing.assert_array_equal((u != v).any(axis=1), altered)
    assert changed == {"Shorts.Clasp.Catch", "Boot.L.Upper", "Boot.R.Upper"}
    prior, after = map(image, (old, new))
    delta = (prior != after).any(axis=2)
    for box in accents.BOXES.values():
        x, y, w, h = box
        assert delta[y:h, x:w].sum() > 18, box
        delta[y:h, x:w] = False
    # The hand chart acquires a small neutral margin around the UV window.
    delta[719:979, 879:1021] = False
    assert not delta.any()
    report, guides = pigment.inventory(new, cfg)
    assert report["parts"]["Uniform.Top"]["vertices"] == len(new["Uniform.Top"].data.vertices)
    assert set(report["charts"]) == set(pigment.CHARTS) and not report["unavailable"]
    svg = folder / "overlay.svg"
    svg.write_text(pigment.sheet(strokes, guides), encoding="utf-8")
    assert "hand" in guides and "bodice" in guides and pigment.read(svg) == strokes
    catch(context, arm, new)
    scene, _ = stage.make(
        context,
        {
            "quality": "studio",
            "body": {"grip": 1, "bust": 1.12},
            "face": {"width": 1.09, "cheeks": 1.17},
            "paint": [strokes[0], strokes[1], strokes[4], strokes[5], strokes[6], strokes[7]],
        },
    )
    assert audit.read_stage(scene)["applied_paint"][0]["mapped_pixels"] > 0
    report = game.export(painted, folder / "colour.glb", motion=True)
    assert report["textures"] == 1 and report["animated"]
    scene, _ = stage.make(context, {"finish": {"accents": 0}, "paint": [strokes[-1]]})
    assert set(audit.read_stage(scene)["applied_paint"][0]["vertices"]) == {"Boot.L.Upper", "Boot.R.Upper"}


def main():
    patches()
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        validate(folder)
        astra_modeler.register()
        try:
            meshes(bpy.context, folder)
        finally:
            astra_modeler.unregister()
    print("SURFACE PAINT PASS", bpy.app.version_string, flush=True)


if __name__ == "__main__":
    main()
