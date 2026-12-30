# SPDX-License-Identifier: GPL-3.0-or-later
"""Rebuild each portrait from its seed, not a saved model. Run in background Blender."""

import argparse
import json
import sys
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "examples" / "styles"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("names", nargs="+")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument(
        "--lock",
        type=Path,
        help="Reuse the exact reference fit and camera of this capture. No line detection.",
    )
    parser.add_argument("--style")
    parser.add_argument("--strength", type=float)
    parser.add_argument(
        "--retouch", type=Path, help="A separate artist pass after fitting. Keep outside the matched study."
    )
    parser.add_argument("--auto", action="store_true")
    parser.add_argument("--trace", action="store_true")
    parser.add_argument("--brows", action="store_true")
    parser.add_argument("--dry", action="store_true")
    parser.add_argument("--samples", type=int, default=8)
    parser.add_argument("--views", default="front,turn")
    parser.add_argument("--game", action="store_true")
    parser.add_argument(
        "--assets-only", action="store_true", help="Build the editable scene without rendering"
    )
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    if not (args.root / "astra_modeler/blender_manifest.toml").is_file():
        raise FileNotFoundError("The root must contain the astra_modeler package")
    sys.path.insert(0, str(args.root.resolve()))
    import astra_modeler

    if Path(astra_modeler.__file__).resolve().parent != (args.root / "astra_modeler").resolve():
        raise RuntimeError("A different version is already loaded. Use a clean Blender process.")
    from astra_modeler.atelier import audit, measure, portrait, stage
    from astra_modeler.atelier.settings import resolve
    from astra_modeler.commands import save_as
    from astra_modeler.spec import digest, read

    if not bpy.app.background or bpy.data.filepath:
        raise RuntimeError("Run in a fresh background Blender process")

    for name in args.names:
        subject = INPUT / name
        src = subject.with_suffix(".json")
        path = INPUT / (name + "-guide.json")
        out = args.out / name
        out.mkdir(parents=True, exist_ok=True)

        def write(key, data):
            (out / (key + ".json")).write_text(
                json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8"
            )

        seed, drawing = read(src), read(path)
        cell = drawing["portrait"]
        marks = cell["marks"]
        if not args.auto:
            # Lock both versions to the same full-frontal projection from corners and chin.
            corners = [marks[k + "." + s] for k in ("inner", "outer") for s in ("L", "R")]
            x, y = (sum(row[i] for row in corners) / len(corners) for i in (0, 1))
            cell["camera"] = dict(yaw=0, pitch=0, roll=0, scale=(marks["chin"][1] - y) / 47, offset=[x, y])
        layout = measure.guide(drawing)
        if args.lock:
            layout = measure.guide(read(args.lock / name / "guide.json"))
            write("trace", read(args.lock / name / "trace.json"))
        elif args.trace:
            from astra_modeler.atelier import trace

            layout, evidence = trace.augment(layout, subject.with_suffix(".png"), brows=args.brows)
            write("trace", evidence)
        settings, report = measure.solve(resolve(seed), layout, apply=True)
        layout = measure.registered(layout, report)
        if args.lock:
            locked = read(args.lock / name / "recipe.json")
            assert locked["face"] == settings["face"] and layout["portrait"]["camera"] == cell["camera"]
        if args.style:
            from astra_modeler.atelier.style import read_reference

            if args.style == "auto":
                analysis = read_reference(subject.with_suffix(".png"), layout)
                write("style", analysis)
                settings["style"].update(analysis["suggested"])
            else:
                settings["style"]["preset"] = args.style
            if args.strength is not None:
                settings["style"]["strength"] = args.strength
            settings = resolve(settings)
        if args.retouch:
            changes = read(args.retouch)
            if not changes or changes.keys() - {"face", "style"}:
                raise ValueError("Retouch face or style only")
            for group, patch in changes.items():
                settings[group].update(patch)
            settings = resolve(settings)
            write("retouch", changes)
        write("recipe", settings)
        write("fit", report)
        write("guide", layout)
        if args.dry:
            continue
        bpy.ops.wm.read_factory_settings(use_empty=True)
        context = bpy.context
        empty = context.scene
        scene, info = stage.make(context, settings, height=887, samples=args.samples)
        bpy.data.scenes.remove(empty)
        bpy.data.orphans_purge(do_recursive=True)
        stage.arrange(context, scene)
        scene.render.film_transparent = False
        scene.render.image_settings.file_format = "PNG"
        scene.render.resolution_percentage = 100
        cell = layout["portrait"]
        cam = cell["camera"]
        model = dict(
            blender=bpy.app.version_string,
            seed=digest(src),
            guide=digest(path),
            render_samples=args.samples,
            camera=cam,
            frames={},
        )
        if args.game:
            from astra_modeler.atelier import game

            checks = audit.inspect(context)
            if not checks["passed"]:
                raise ValueError(checks["errors"])
            write("audit", checks)
            model["game"] = game.export(scene, out / "model.glb", shading="cel", motion=True)
        for view in ["front"] if args.assets_only else args.views.split(","):
            angle = {"front": 0, "turn": 35, "reverse": -35, "side": 90, "blink": -18, "joy": -26}[view]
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
                        + (0 if abs(angle) == 90 else (7 if angle > 0 else -7)) * cam["scale"],
                        cam["offset"][1],
                    ],
                )
            )
            data = bpy.data.cameras.new("Study " + view)
            camera = bpy.data.objects.new(data.name, data)
            scene.collection.objects.link(camera)
            camera["aspect"] = cell["crop"][2] / cell["crop"][3]
            camera.hide_set(True)
            portrait.closeup(scene, camera, {**cell, "camera": active}, settings)
            if view == "front":
                save_as(out / "model.blend")
                if args.assets_only:
                    continue
            if view in ("blink", "joy"):
                from astra_modeler.atelier.pose import expression

                arm, _ = audit.members(scene)
                expression(
                    arm, {"Blink": 1.0, "Look.L": 1.0} if view == "blink" else {"Joy": 0.85, "Look.R": 0.56}
                )
                context.view_layer.update()
            image = out / (view + ".png")
            scene.render.filepath = str(image.resolve())
            if "FINISHED" not in bpy.ops.render.render(write_still=True, scene=scene.name):
                raise RuntimeError("Failed to capture " + view)
            model["frames"][view] = dict(camera=active, sha256=digest(image))
            if view in ("blink", "joy"):
                expression(arm, {})
                context.view_layer.update()
        write("capture", model)
        print("PORTRAIT", name, "OK", flush=True)


if __name__ == "__main__":
    main()
