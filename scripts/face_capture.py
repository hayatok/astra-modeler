# SPDX-License-Identifier: GPL-3.0-or-later
"""Rebuild the six portraits with fixed 0.13.1 recipes, hair, framing and key light."""

import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "examples/styles"
SUBJECTS = ("Cel", "Wash", "Jewel", "Ink", "Sora", "Mio")
BASE = ROOT / "dist/Astra-0.13.1-Recipes.zip"


def fingerprints(scene):
    """Exact fingerprints, including all shape keys, for the controlled comparisons."""

    def array(collection, prop, size, dtype="f"):
        buf = np.empty(len(collection) * size, dtype=dtype)
        collection.foreach_get(prop, buf)
        return buf.tobytes()

    def sha(*xs):
        return hashlib.sha256(b"".join(xs)).hexdigest()

    result = {}
    for obj in scene.objects:
        if obj.type != "MESH" or not (key := obj.get("astra_piece", "")):
            continue
        mesh = obj.data
        states = mesh.shape_keys
        assert key not in result, key
        result[key] = dict(
            vertices=len(mesh.vertices),
            faces=len(mesh.polygons),
            transform=[list(x) for x in obj.matrix_world],
            mesh=sha(
                array(mesh.vertices, "co", 3),
                array(mesh.loops, "vertex_index", 1, "i"),
                array(mesh.polygons, "loop_total", 1, "i"),
            ),
            keys={k.name: sha(array(k.data, "co", 3)) for k in states.key_blocks} if states else {},
            colors=[sha(array(c.data, "color", 4)) for c in mesh.color_attributes],
            normals=sha(array(mesh.corner_normals, "vector", 3)),
            uv=[sha(array(v.data, "uv", 2)) for v in mesh.uv_layers],
        )
    assert "Face.Head" in result
    return dict(sorted(result.items()))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("names", nargs="*")
    parser.add_argument("--views", default="front,turn,profile,blink,joy")
    parser.add_argument("--percent", type=int, default=100)
    parser.add_argument("--samples", type=int, default=6)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--audit", action="store_true")
    parser.add_argument("--game", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    sys.path.insert(0, str(args.root.resolve()))
    import astra_modeler
    from astra_modeler.atelier import audit, game, portrait, stage
    from astra_modeler.atelier.hair import Layout
    from astra_modeler.commands import save_as
    from astra_modeler.spec import digest

    assert Path(astra_modeler.__file__).resolve().parent == (args.root / "astra_modeler").resolve()
    if not bpy.app.background or bpy.data.filepath:
        raise RuntimeError("Use a clean background Blender process")
    with zipfile.ZipFile(BASE) as base:
        for name in args.names or SUBJECTS:
            assert name in SUBJECTS
            out = args.out / name
            out.mkdir(parents=True, exist_ok=True)

            def write(key, data):
                (out / (key + ".json")).write_text(
                    json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8"
                )

            cfg = json.loads(base.read(name + "/recipe.json"))
            guide = json.loads(base.read(name + "/guide.json"))
            write("recipe", cfg)
            write("guide", guide)
            layout = Layout(cfg)
            write("hair", layout.description())
            if args.game:
                from astra_modeler.atelier import guides, hairfit

                write("distance", hairfit.residuals(layout))
                bpy.ops.wm.read_factory_settings(use_empty=True)
                empty = bpy.context.scene
                drawing = guides.make(bpy.context, cfg)
                bpy.data.scenes.remove(empty)
                bpy.data.orphans_purge(do_recursive=True)
                assert guides.read(drawing) == cfg
                save_as(out / "hair.blend")
            bpy.ops.wm.read_factory_settings(use_empty=True)
            ctx = bpy.context
            empty = ctx.scene
            scene, info = stage.make(ctx, cfg, height=887, samples=args.samples)
            bpy.data.scenes.remove(empty)
            bpy.data.orphans_purge(do_recursive=True)
            stage.arrange(ctx, scene)
            scene.render.film_transparent = False
            scene.render.image_settings.file_format = "PNG"
            scene.render.resolution_percentage = args.percent
            cell = guide["portrait"]
            cam = cell["camera"]
            model = dict(
                blender=bpy.app.version_string,
                source=digest(ART / (name + ".png")),
                baseline=digest(BASE),
                plan=info["hair_plan_id"],
                render_samples=args.samples,
                percent=args.percent,
                camera=cam,
                frames={},
            )
            write("fingerprints", fingerprints(scene))
            if args.game or args.audit:
                checks = audit.inspect(ctx)
                write("audit", checks)
                print("AUDIT", name, checks["errors"], checks["review"], flush=True)
                if args.game:
                    if not checks["passed"]:
                        raise ValueError(checks["errors"])
                    model["game"] = game.export(scene, out / "model.glb", shading="cel", motion=True)
            for view in args.views.split(","):
                angle = {
                    "front": 0,
                    "turn": 35,
                    "profile": 62,
                    "reverse": -35,
                    "side": 90,
                    "back": 180,
                    "high": -38,
                    "wide": 0,
                    "far": 35,
                    "crown": 0,
                    "blink": -18,
                    "joy": -26,
                }[view]
                active = (
                    cam
                    if not angle
                    else dict(
                        yaw=angle,
                        pitch=0,
                        roll=0,
                        scale=cam["scale"],
                        offset=[
                            cell["crop"][2] / 2
                            + (0 if abs(angle) >= 90 else (7 if angle > 0 else -7)) * cam["scale"],
                            cam["offset"][1],
                        ],
                    )
                )
                if view in ("back", "wide", "far", "high", "crown"):
                    active = dict(
                        yaw=angle,
                        pitch={"high": 27, "crown": 78}.get(view, 0),
                        roll=0,
                        scale=4.30,
                        offset=[443.5, 460.0],
                    )
                data = bpy.data.cameras.new("Study " + view)
                camera = bpy.data.objects.new(data.name, data)
                scene.collection.objects.link(camera)
                camera["aspect"] = cell["crop"][2] / cell["crop"][3]
                camera.hide_set(True)
                portrait.closeup(scene, camera, {**cell, "camera": active}, cfg)
                if view == "front" and args.game:
                    stage.arrange(ctx, scene)
                    save_as(out / "model.blend")
                if view in ("blink", "joy"):
                    from astra_modeler.atelier.pose import expression

                    arm, _ = audit.members(scene)
                    expression(
                        arm,
                        {"Blink": 1.0, "Look.L": 1.0} if view == "blink" else {"Joy": 0.85, "Look.R": 0.56},
                    )
                    ctx.view_layer.update()
                image = out / (view + ".png")
                scene.render.filepath = str(image.resolve())
                if "FINISHED" not in bpy.ops.render.render(write_still=True, scene=scene.name):
                    raise RuntimeError("Failed to render " + view)
                model["frames"][view] = dict(camera=active, sha256=digest(image))
                if view in ("blink", "joy"):
                    expression(arm, {})
                    ctx.view_layer.update()
            write("capture", model)
            print("CAPTURED", name, flush=True)


if __name__ == "__main__":
    main()
