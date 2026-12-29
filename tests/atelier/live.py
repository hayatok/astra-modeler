# SPDX-License-Identifier: GPL-3.0-or-later
"""Real GUI operator path in background Blender. No desktop, network or startup file."""

import sys
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import astra_modeler
from astra_modeler.atelier import review
from astra_modeler.spec import read


def run(job):
    assert bpy.ops.astra.atelier(action=job) == {"FINISHED"}, job
    return bpy.context.scene.astra_builder


def current(scene):
    r = scene.render
    im = r.image_settings
    return (
        len(bpy.data.cameras),
        scene.camera.name,
        r.filepath,
        r.resolution_x,
        r.resolution_y,
        r.pixel_aspect_x,
        r.pixel_aspect_y,
        r.resolution_percentage,
        r.use_border,
        r.film_transparent,
        r.use_compositing,
        r.use_sequencer,
        im.file_format,
        im.color_mode,
        im.color_depth,
        scene.cycles.samples,
    )


def verify(root):
    root.mkdir()
    base = ROOT / "examples/atelier"
    context = bpy.context
    settings = context.scene.astra_builder
    settings.file = str(base / "nagi.json")
    settings.drawing = str(base / "Nagi.png")
    settings.guide = str(base / "nagi-guide.json")
    settings.folder = str(root)
    run("load")
    s = run("match")
    s = run("outline")
    fit = read(Path(s.last) / "outline.json")
    assert fit["applied"] and fit["after"]["mean"] > fit["before"]["mean"]
    assert set(fit["before"]["outline"]) == {"front", "side"}
    run("guides")
    s = run("build")
    scene = context.scene
    s.shot = "front"
    r = scene.render
    scene.cycles.samples = 2
    r.use_border = r.use_sequencer = r.film_transparent = True
    r.resolution_x, r.resolution_y = 914, 615
    r.resolution_percentage = 55
    r.pixel_aspect_y = 2.0
    r.image_settings.file_format = "OPEN_EXR"
    r.image_settings.color_mode = "RGBA"
    r.image_settings.color_depth = "32"
    prior = current(scene)
    old = Path(run("board").last)
    assert prior == current(scene), (current(scene), prior)
    report = read(old / "comparison.json")
    assert min(m["iou"] for m in report["views"].values()) > 0.70
    s.previous = str(old)
    camera = next(o for o in scene.objects if o.get("shot") == "side")
    camera.data.shift_x += 0.04
    camera_at = camera.data.shift_x
    # A genuine unsaved edit must show up in both the regular and aligned views.
    for obj in scene.objects:
        if obj.get("astra_piece", "").startswith("Hair.Tail"):
            obj.hide_render = True
    latest = Path(run("board").last)
    assert prior == current(scene) and camera.data.shift_x == camera_at
    record = read(latest / "revision.json")
    assert "side" in record["skipped"]
    assert len(record["pairs"]) == 6, record
    assert any(row.get("silhouette_changed_pixels", 0) > 100 for row in record["pairs"])
    assert old != latest and read(old / "comparison.json") == report
    assert "before-front.png" in (latest / "index.html").read_text(encoding="utf-8")
    s.pose = "wave"
    run("pose")
    try:
        review.current(context, root, ["front"], drawing=Path(s.drawing), layout=read(s.guide))
    except ValueError as err:
        assert "standing" in str(err)
    else:
        raise AssertionError("Compared a waving pose against a standing design")
    assert prior == current(scene)
    print("ATELIER LIVE PASS", bpy.app.version_string, flush=True)


if __name__ == "__main__":
    astra_modeler.register()
    try:
        verify(Path(sys.argv[sys.argv.index("--") + 1]).resolve())
    finally:
        astra_modeler.unregister()
