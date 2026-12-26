# SPDX-License-Identifier: GPL-3.0-or-later
"""Paired iris visibility on actual meshes, plus optional orthographic presentation keys."""

import numpy as np
from mathutils import Matrix

from ..character.geometry import rotation
from ..projection import Camera
from ..scene import local_vertices, transform
from ..spec import integer
from .design import framing


def axes(row, shot):
    center, span, basis = framing(row, shot)
    base = rotation(row.get("rotate", [0, 0, 0]))
    scale = row.get("scale", 1)
    return base @ center * scale + np.asarray(row.get("origin", [0, 0, 0])), span * scale, base @ basis


def aim(scene, camera, row, shot, size):
    return place(scene, camera, *axes(row, shot), size)


def place(scene, camera, center, span, mat, size):
    right, away, up = mat.T
    camera.location = center - away * span * 5
    camera.rotation_euler = Matrix([right.tolist(), up.tolist(), (-away).tolist()]).transposed().to_euler()
    camera.data.ortho_scale = span
    camera.data.clip_start = span * 0.001
    camera.data.clip_end = span * 16
    scene.camera = camera
    scene.render.resolution_x = scene.render.resolution_y = size
    return dict(center=center.tolist(), span=float(span), right=right.tolist(), up=up.tolist(), size=size)


def visibility(world, row, size=512, yaws=(-60, -45, -35, -28, 0, 28, 35, 45, 60), *, extra=()):
    """Fraction of the naturally visible iris remaining after adding hair. No beauty threshold."""
    size = integer(size, 128, 1024, "sampling resolution")
    pre = row["name"] + "."
    face = world.group(n for n in world.names if n.startswith(pre + "Face."))
    locks = [n for n in world.names if n.startswith(pre + "Hair.")]
    hair = world.group(locks) if locks else None
    center, span, base = axes(row, "front")
    data = []
    for yaw, pitch in [*((a, 0) for a in yaws), *extra]:
        cam = Camera("front", center, size / span, size, size, span * 5)
        basis = base @ rotation([0, 0, yaw])
        x, y, z = (basis @ rotation([-pitch, 0, 0]) if pitch else basis).T
        cam.axes = np.array([x, z, -y])
        for side in ("L", "R"):
            iris = pre + "Face." + side + ".Eye.Iris"
            x0, y0, x1, y1 = cam.rect(world.surface(iris).points)
            p = np.mgrid[x0:x1, y0:y1].reshape(2, -1).T
            ids, d = cam.rays(face.tree, pixels=p)
            seen = (ids >= 0) & (face.owners(ids) == face.names.index(iris))
            total = int(seen.sum())
            hidden = {}
            if hair and total:
                hits, depth = cam.rays(hair.tree, pixels=p[seen])
                hit = hits[(hits >= 0) & (depth < d[seen] - span * 1.0e-6)]
                ix, count = np.unique(hair.owners(hit), return_counts=True)
                hidden = {hair.names[i].removeprefix(pre): int(n) for i, n in zip(ix, count)}
            visible = total - sum(hidden.values())
            data.append(
                dict(
                    yaw=yaw,
                    **({"pitch": pitch} if pitch else {}),
                    side=side,
                    bare=total,
                    visible=visible,
                    ratio=round(visible / total, 5) if total else None,
                    blocked=hidden,
                    status="too_small" if total < 24 else "review" if visible < total * 0.5 else "visible",
                )
            )
    return data


def bind_camera(scene, objects, row):
    """Create native, expression-safe additive keys. The original sculpt stays untouched."""
    art = row.get("art", {})
    if "Face.Head" not in objects:
        raise ValueError("View corrections require an Astra head")
    ctr, _, orientation = axes(row, "front")
    unit = row.get("scale", 1)
    total = 0
    for sign in (-1, 1):
        # Camera Z is the sightline from object toward camera, in world space.
        side = orientation[:, 0] * sign
        fwd = -orientation[:, 1]

        def dot(v):
            return "(" + "+".join(f"{a:.6f}*{k}" for a, k in zip(v, "xyz")) + ")"

        expr = "max(0,min(1,(" + dot(side) + "-0.14)*1.9))*max(0,min(1,(" + dot(fwd) + "-0.08)*2.1))"
        for piece, obj in objects.items():
            if not piece.startswith("Face."):
                continue
            source = local_vertices(obj.data)
            pts = transform(source, obj.matrix_world)
            x, y, z = ((pts - ctr) @ orientation / unit).T
            z = z + 0.092
            far = -0.19 * sign
            mask = np.clip((-y - 0.08) * 4, 0, 1)
            soft = np.exp(-(((x - far) / 0.15) ** 4) - ((z - 0.018) / 0.135) ** 4)
            eye = (x - far) * 0.22 * soft * art.get("far_eye", 0)
            jaw = (
                -0.021 * sign * np.exp(-((x / 0.18) ** 2) - ((z + 0.384) / 0.092) ** 2) * art.get("chin", 0)
            )
            delta = (eye + jaw) * mask
            if np.max(abs(delta)) < 0.00001:
                continue
            if not obj.data.shape_keys:
                obj.shape_key_add(name="Basis", from_mix=False)
            block = obj.shape_key_add(name="Astra view " + ("+" if sign > 0 else "-"), from_mix=False)
            world = pts + delta[:, None] * orientation[:, 0] * unit
            placed = transform(world, obj.matrix_world.inverted())
            block.data.foreach_set("co", np.ascontiguousarray(placed, dtype=np.float32).ravel())
            driver = block.driver_add("value").driver
            driver.type = "SCRIPTED"
            for i, letter in enumerate("xyz"):
                var = driver.variables.new()
                var.name = letter
                var.type = "SINGLE_PROP"
                target = var.targets[0]
                target.id_type = "SCENE"
                target.id = scene
                target.data_path = f"camera.matrix_world[2][{i}]"
            driver.expression = expr
            total += 1
    return dict(keys=total, space="rest_head", camera="orthographic", mode="cosine_falloff")
