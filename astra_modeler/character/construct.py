# SPDX-License-Identifier: GPL-3.0-or-later
"""Create or revise a named assembly. Revisions never replace an entire scene."""

import hashlib
import json
import re

import bpy
import numpy as np

from ..forms import _name
from ..scene import array, local_vertices, topology
from ..spec import boolean_flags, keys, number, vector
from .geometry import Frame
from .materials import material, palette

COMPONENTS = {
    "figure": ("face", "hair", "hands", "skirt", "sleeve", "outfit"),
    "portrait": ("face", "hair", "outfit"),
    "head": ("face", "hair"),
    "face": ("face",),
    "hair": ("hair",),
    "lock": ("lock",),
    "hand": ("hand",),
    "hands": ("hands",),
    "skirt": ("skirt",),
    "sleeve": ("sleeve",),
}
KEY = "astra_character_v3"


def layout(spec):
    kind = spec.get("part", "head")
    if kind not in COMPONENTS:
        raise ValueError("Character parts: " + ", ".join(COMPONENTS))
    keys(
        spec,
        (
            "name",
            "part",
            "origin",
            "scale",
            "rotate",
            "quality",
            "palette",
            "style",
            "profiles",
            "art",
            *COMPONENTS[kind],
        ),
        ("name",),
        "character",
    )
    quality = spec.get("quality", "studio")
    if quality not in ("draft", "studio"):
        raise ValueError("Use draft or studio quality")
    scale = number(spec.get("scale", 1), 0.01, 100, "scale")
    origin = vector(spec.get("origin", [0, 0, 0]))
    g = Frame(palette(spec), quality).child(at=origin, rotate=spec.get("rotate", [0, 0, 0]), scale=scale)
    if kind in ("figure", "portrait", "head", "face", "hair"):
        z = 8.90 if kind == "figure" else 0
        head = g.child(at=(0, 0, z))
        if kind != "hair":
            from .face import face

            face(head.child("Face"), spec.get("face", {}))
        if kind != "face":
            from .hair import hair

            hair(head.child("Hair"), spec.get("hair", {}))
    if kind == "lock":
        from .hair import guide

        guide(g.child("Lock"), spec.get("lock", {}))
    if kind in ("figure", "hand", "hands"):
        from .hands import make_hands

        make_hands(g, spec, kind)
    if kind in ("skirt", "sleeve", "figure", "portrait"):
        from .clothes import costume

        costume(g, spec, kind)
    if frame_missing := set(g.owners.values()).difference(g.pieces):
        raise ValueError(f"Missing pin owners: {sorted(frame_missing)}")
    if "profiles" in spec:
        from .profiles import apply

        apply(g, spec["profiles"])
    if "art" in spec:
        from ..studio.design import sculpt

        sculpt(g, spec)
    if kind in ("portrait", "figure"):
        from .drape import clear
        from .pose import pose

        pose(g, spec)
        g.shifts.update(clear(g, spec.get("outfit", {})))
    return g


def _state(obj):
    """Fast edit guard on the data a rebuild would replace. Materials are retained on update."""
    m = obj.data
    h = hashlib.sha256()
    for block in (
        np.asarray(obj.matrix_world, dtype=np.float32),
        local_vertices(m),
        *topology(m),
        array(m.edges, "vertices", 2, np.int32),
        array(m.polygons, "use_smooth", 1, np.bool_),
    ):
        h.update(block.tobytes())
    for a in m.attributes:
        # Skip Blender's selection state and built-in storage.
        if a.name in (
            "position",
            "sharp_face",
            ".corner_vert",
            ".edge_verts",
            ".corner_edge",
        ) or a.name.startswith(".select"):
            continue
        h.update(a.name.encode("utf8"))
        if a.name == "Astra.tint" and a.data_type == "FLOAT_COLOR" and a.domain == "POINT":
            h.update(array(a.data, "color", 4).tobytes())
        else:
            h.update(b"extra")
    h.update(str(m.has_custom_normals).encode())
    return h.hexdigest()


def protected_part(context, root, name, key):
    """Find the original editable object, even when the active selection is elsewhere."""
    obj = bpy.data.objects.get(key)
    if (
        not obj
        or obj.type != "MESH"
        or key not in root.all_objects
        or obj.get(KEY) != name
        or not obj.visible_get(view_layer=context.view_layer)
    ):
        raise ValueError("Missing, hidden or replaced character part: " + key)
    return obj


def require_pristine(obj):
    if (
        obj.library
        or obj.data.library
        or obj.override_library
        or obj.data.override_library
        or obj.modifiers
        or obj.parent
        or obj.constraints
        or len(obj.vertex_groups)
        or obj.data.users != 1
        or obj.data.shape_keys
        or obj.data.animation_data
        or obj.animation_data
        or obj.data.get(KEY) != _state(obj)
        or any(k != KEY for k in obj.data.keys())
    ):
        raise ValueError(obj.name + ": user edit detected. Create a new assembly to retain edits.")
    if len(obj.data.materials) != 1 or not obj.data.materials[0]:
        raise ValueError("Restore the material slot for " + obj.name)


def _source(piece):
    h = hashlib.sha256()
    h.update(np.asarray(piece.points, dtype="<f4").tobytes())
    if piece.colors is not None:
        h.update(np.asarray(piece.colors, dtype="<f4").tobytes())
    h.update(str((piece.role, piece.smooth, len(piece.faces))).encode())
    h.update(np.fromiter((len(f) for f in piece.faces), np.int32).tobytes())
    h.update(np.fromiter((i for f in piece.faces for i in f), np.int32).tobytes())
    return h.hexdigest()


def collection_name(name):
    if not isinstance(name, str) or not re.fullmatch(r"[\w-]{1,22}", name) or len(name.encode()) > 25:
        raise ValueError("Use 1 to 22 letters, digits, _ or - (up to 25 UTF-8 bytes) for a character name")
    return "Astra." + name


def read_character(context, name):
    collection = bpy.data.collections.get(collection_name(name))
    if (
        not collection
        or collection.library
        or collection not in context.scene.collection.children_recursive
    ):
        raise ValueError("No local character collection for " + name)
    if KEY not in collection:
        raise ValueError("Select a character assembly generated with Astra 0.3")
    stored = json.loads(collection[KEY])
    if stored["recipe"]["name"] != name:
        raise ValueError("Character collection has been renamed")
    return collection, stored


def _new_mesh(name, piece, origin, txn, frame):
    m = bpy.data.meshes.new(name)
    txn.meshes.append(m)
    local = piece.points - origin
    if not np.isfinite(local).all() or abs(local).max() > 1e6:
        raise ValueError(name + ": invalid geometry")
    m.from_pydata(local.tolist(), [], piece.faces)
    m.update(calc_edges=True)
    if m.validate(clean_customdata=False):
        raise ValueError(name + ": invalid topology")
    if piece.smooth:
        m.polygons.foreach_set("use_smooth", np.fromiter((len(f) <= 4 for f in piece.faces), np.bool_))
    # A complete color layer also covers parts that use plain Principled base colors.
    # This lets the fast Solid / Attribute viewport show the irises and their surroundings.
    tint = m.color_attributes.new(name="Astra.tint", type="FLOAT_COLOR", domain="POINT")
    colors = piece.colors if piece.colors is not None else frame.color(piece.role)
    if not np.isfinite(colors).all():
        raise ValueError("Invalid vertex colors")
    rgba = np.ones((len(local), 4), np.float32)
    rgba[:, :3] = np.clip(colors, 0, 1)
    tint.data.foreach_set("color", rgba.ravel())
    m.color_attributes.active_color = tint
    m.update()
    m.calc_loop_triangles()
    areas = array(m.loop_triangles, "area")
    if not len(areas) or not np.isfinite(areas).all() or areas.min() <= 1.0e-16:
        raise ValueError(name + ": collapsed faces. Check parameters or scale.")
    return m


def _revision(row, context):
    name = row["name"]
    root, stored = read_character(context, name)
    spec = stored["recipe"].copy()
    # Only shape controls are unlocked. The origin, palette and assembly type are invariant.
    fields = COMPONENTS[spec.get("part", "head")]
    keys(row, ("name", "update", "profiles", "art", *fields), ("name",), "character revision")
    if "art" in row:
        spec["art"] = row["art"]
    if "profiles" in row:
        spec["profiles"] = row["profiles"]
    for k in fields:
        if k in row:
            if not isinstance(row[k], dict):
                raise ValueError("Use an object for " + k)
            old = spec.get(k, {})
            if k in ("hand", "hands"):
                from .hands import merge_hand

                spec[k] = merge_hand(old, row[k])
                if k == "hands":
                    for side in "LR":
                        if side in row[k]:
                            spec[k][side] = merge_hand(old.get(side, {}), row[k][side])
            else:
                spec[k] = {**old, **row[k]}
            if k == "skirt" and "crease_map" not in row[k] and ("folds" in row[k] or "style" in row[k]):
                spec[k].pop("crease_map", None)
            if (
                k == "hair"
                and "style" in row[k]
                and row[k]["style"] != old.get("style", "long")
                and "length" not in row[k]
            ):
                spec[k].pop("length", None)
    return root, stored, spec


def _add(context, txn, row, inspect_layout=None):
    if not isinstance(row, dict) or "name" not in row:
        raise ValueError("Each character assembly needs a name")
    boolean_flags(row, "update")
    name = row["name"]
    title = collection_name(name)
    revise = row.get("update", False)
    if revise:
        root, stored, spec = _revision(row, context)
    else:
        if title in bpy.data.collections:
            raise ValueError(f"{title} exists. Choose another name or use update=true.")
        stored = {}
        spec = {k: v for k, v in row.items() if k != "update"}
    frame = layout(spec)
    total = sum(len(p.points) for p in frame.pieces.values())
    txn.vertex_budget -= total
    if not frame.pieces or txn.vertex_budget < 0 or len(frame.pieces) > 1500:
        raise ValueError("Character budget exceeded. Reduce detail or split the build.")
    if inspect_layout is not None:
        inspect_layout(frame, spec)
    meshes = {_name(name + "." + key): piece for key, piece in frame.pieces.items()}
    if revise:
        if set(meshes) != set(stored["objects"]):
            raise ValueError("Revision changes the part list. Build it under a new name.")
    else:
        root = bpy.data.collections.new(title)
        txn.collections.append(root)
        context.scene.collection.children.link(root)
        if root.name != title:
            raise ValueError("Blender renamed the character collection")
    groups = {}
    created, edited, tracked = [], [], {}
    for key, piece in meshes.items():
        source = _source(piece)
        obj = bpy.data.objects.get(key)
        if revise:
            obj = protected_part(context, root, name, key)
            if source == stored["objects"][key]:
                continue
            require_pristine(obj)
            old = obj.data
            m = _new_mesh(key, piece, np.asarray(obj.location), txn, frame)
            m.materials.append(old.materials[0])
            txn.swap(obj, m)
            edited.append(key)
        else:
            if obj:
                raise ValueError("Object name exists: " + key)
            # Keep an editable pivot on each part. Round in the same precision Blender stores.
            origin = piece.pivot.astype(np.float32).astype(float)
            m = _new_mesh(key, piece, origin, txn, frame)
            m.materials.append(material(piece, frame, txn))
            obj = bpy.data.objects.new(key, m)
            txn.created.append(obj)
            obj.location = origin
            obj[KEY] = name
            subgroup = piece.key.split(".")[0]
            if subgroup not in groups:
                coll = bpy.data.collections.new(title + "." + subgroup)
                txn.collections.append(coll)
                root.children.link(coll)
                groups[subgroup] = coll
            groups[subgroup].objects.link(obj)
            if obj.name != key:
                raise ValueError("Blender renamed a generated character part")
            created.append(
                dict(
                    name=key,
                    vertices=len(m.vertices),
                    faces=len(m.polygons),
                    triangles=len(m.loop_triangles),
                    kind="character",
                    role=piece.role,
                )
            )
        tracked[key] = source
    # A changed option can matter on the next edit even when the present geometry
    # needs no correction (for example a short bob that clears the entire jacket).
    if revise and not edited and spec == stored["recipe"]:
        raise ValueError("No generated shapes changed")
    context.view_layer.update()
    for key in tracked:
        obj = bpy.data.objects[key]
        obj.data[KEY] = _state(obj)
    saved = dict(
        recipe=spec, objects={**stored.get("objects", {}), **tracked}, pins=frame.pins, owners=frame.owners
    )
    txn.metadata(root, KEY, json.dumps(saved, ensure_ascii=False, allow_nan=False, separators=(",", ":")))
    receipt = dict(
        name=name,
        part=spec.get("part", "head"),
        vertices=total,
        objects=len(meshes),
        updated=edited,
        settings_only=bool(revise and not edited),
        pins=frame.pins,
        hair_displacements=frame.shifts,
        recipe=spec,
    )
    return created, receipt


def construct(context, txn, rows, *, inspect_layout=None):
    if not isinstance(rows, list) or not 1 <= len(rows) <= 32:
        raise ValueError("Use a list of 1 to 32 character assemblies")
    created, receipts = [], []
    for row in rows:
        new, description = _add(context, txn, row, inspect_layout)
        created.extend(new)
        receipts.append(description)
    return created, receipts
