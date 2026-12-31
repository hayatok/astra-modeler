# SPDX-License-Identifier: GPL-3.0-or-later
"""Public Atelier construction API, version 1.

The registry accepts plain data only, with no paths or imports in the recipe.
Builders can run in a separate process and deliver a bounded JSON pack.
Only build(), inspect(), pose(), export(), retune(), pick() and capture_frame() need Blender.
"""

import json
import re
from copy import deepcopy

from .atelier.options import EXPRESSIONS
from .atelier.settings import LIMITS
from .character.materials import BASE
from .observe import fresh
from .spec import MAX_JSON_BYTES, InputError, fingerprint, identifier, keys, number, read, vector

FORMAT = "astra-extension-1"
MAX_PACKS = 16
MAX_EXPRESSIONS = 24
MAX_GARMENTS = 64
MAX_VERTICES = 120000
MAX_FACES = 240000
# These controls keep the vertex correspondence needed by shape keys.
CONTROLS = ("mouth", "mouth_width", "mouth_shape", "mouth_level", "smile", "lip_bow", "brow", "brow_arch")
_RESERVED = {*EXPRESSIONS, "Basis", "atelier_rig", "astra_channels", "astra_extensions"}


def _label(value, field, limit=32):
    if (
        not isinstance(value, str)
        or len(value) > limit
        or not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]*(?:\.[a-zA-Z0-9_-]+)*", value, flags=re.ASCII)
    ):
        raise ValueError(f"{field} must be a short dotted identifier (up to {limit} characters)")
    return value


def _id(ref):
    name = _label(ref["id"], "extension id", 32)
    identifier(name.split(".")[0])
    version = ref["version"]
    if not isinstance(version, str) or not re.fullmatch(
        r"(?:0|[1-9][0-9]{0,5})(?:\.(?:0|[1-9][0-9]{0,5})){2}", version
    ):
        raise ValueError(f"{name}: use an exact major.minor.patch version")
    return name, version


def requirements(refs):
    if not isinstance(refs, list) or len(refs) > MAX_PACKS:
        raise ValueError(f"Use up to {MAX_PACKS} extension references")
    seen = set()
    for ref in refs:
        keys(ref, ("id", "version", "sha256"), ("id", "version"), "extension reference")
        name, _ = _id(ref)
        if name.casefold() in seen:
            raise ValueError("Duplicate extension id: " + name)
        seen.add(name.casefold())
        if "sha256" in ref and (
            not isinstance(ref["sha256"], str) or not re.fullmatch("[a-f0-9]{64}", ref["sha256"])
        ):
            raise ValueError(f"{name}: invalid content digest")
    return deepcopy(refs)


def _expression(label, controls):
    _label(label, "expression", 31)
    if label.casefold() in {key.casefold() for key in _RESERVED}:
        raise ValueError(f"Reserved expression: {label}")
    keys(controls, CONTROLS, location=label)
    if not controls:
        raise ValueError(f"{label}: choose at least one control")
    for key, val in controls.items():
        _, lo, hi = LIMITS["face"][key]
        number(val, lo, hi, label + "." + key)


def _points(points, name):
    if not isinstance(points, list) or not 3 <= len(points) <= MAX_VERTICES:
        raise ValueError(f"{name}: invalid number of vertices")
    for i, p in enumerate(points):
        if max(map(abs, vector(p, 3, f"{name}.vertices[{i}]"))) > 2000:
            raise ValueError(f"{name}: vertex outside design space")


def _mesh(item, name):
    _points(item["vertices"], name)
    n = len(item["vertices"])
    faces = item["faces"]
    if not isinstance(faces, list) or not 1 <= len(faces) <= MAX_FACES:
        raise ValueError(f"{name}: invalid number of faces")
    for i, face in enumerate(faces):
        if (
            not isinstance(face, (list, tuple))
            or len(face) not in (3, 4)
            or any(type(k) is not int or not 0 <= k < n for k in face)
            or len(set(face)) != len(face)
        ):
            raise ValueError(f"{name}.faces[{i}] needs distinct triangle or quad indices")
    if item.get("space", "torso") not in ("head", "torso", "arm", "foot", "shorts", "leg"):
        raise ValueError(f"{name}: unknown construction space")
    weights = item["weights"]
    if isinstance(weights, str):
        if weights != "surface":
            _label(weights, name + ".weights", 63)
    else:
        if not isinstance(weights, list) or len(weights) != n:
            raise ValueError(f"{name}: supply one weight map per vertex")
        for i, row in enumerate(weights):
            field = f"{name}.weights[{i}]"
            if not isinstance(row, dict) or not 1 <= len(row) <= 4:
                raise ValueError(f"{field}: use 1 to 4 influences")
            for bone in row:
                _label(bone, field, 63)
            if abs(sum(number(v, 1.0e-8, 1, field) for v in row.values()) - 1) > 1.0e-6:
                raise ValueError(f"{field}: weights must sum to one")


def _garment(label, item):
    _label(label, "garment", 28)
    base = ("kind", "anchor", "role", "check_against", "max_gap_mm")
    if not isinstance(item, dict) or item.get("kind") not in ("cuff_trim", "mesh"):
        raise ValueError(f"{label}: choose cuff_trim or mesh")
    if item["kind"] == "mesh":
        keys(
            item,
            (*base, "vertices", "faces", "weights", "space"),
            (*base[:3], "vertices", "faces", "weights"),
            label,
        )
        _mesh(item, label)
    else:
        keys(item, (*base, "position", "radius"), base[:3], label)
        if item["anchor"] not in ("Arm.L.Cuff", "Arm.R.Cuff"):
            raise ValueError(f"{label}: choose Arm.L.Cuff or Arm.R.Cuff")
        number(item.get("position", 0.5), 0.04, 0.96, label + ".position")
        number(item.get("radius", 0.78), 0.12, 1.9, label + ".radius")
    _label(item["anchor"], label + ".anchor", 63)
    if not isinstance(item["role"], str) or item["role"] not in BASE:
        raise ValueError(f"{label}: unknown palette role")
    checks = item.get("check_against", [])
    if not isinstance(checks, list) or len(checks) > 12:
        raise ValueError(f"{label}: use up to 12 clearance targets")
    for target in checks:
        _label(target, label + ".check_against", 63)
    if len(checks) != len(set(checks)) or item["anchor"] in checks:
        raise ValueError(f"{label}: choose distinct clearance targets other than the attachment")
    number(item.get("max_gap_mm", 2.0), 0.01, 100.0, label + ".max_gap_mm")


def _encode(pack):
    # Pretty printing can make a valid large mesh exceed the read limit on the next build.
    data = json.dumps(pack, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
    if len(data) > MAX_JSON_BYTES:
        raise ValueError(f"{pack['id']}: extension exceeds the 32 MiB JSON limit")
    return data


def _validate(pack):
    fields = ("format", "id", "version", "garments", "expressions")
    keys(pack, fields, fields[:3], "extension")
    name, version = _id(pack)
    if pack["format"] != FORMAT:
        raise ValueError(f"{name}: expected {FORMAT}")
    if not (pack.get("expressions") or pack.get("garments")):
        raise ValueError(f"{name}: empty extension")
    for field, check, limit in (
        ("garments", _garment, MAX_GARMENTS),
        ("expressions", _expression, MAX_EXPRESSIONS),
    ):
        data = pack.get(field, {})
        if not isinstance(data, dict) or len(data) > limit:
            raise ValueError(f"{name}: use up to {limit} {field}")
        for key, item in data.items():
            check(key, item)
    _encode(pack)
    return dict(id=name, version=version, sha256=fingerprint(pack))


def extension(name, version, *, garments=None, expressions=None):
    """Validate a data-only extension. Save the returned dictionary as ordinary JSON."""
    pack = dict(
        format=FORMAT,
        id=name,
        version=version,
        garments={} if garments is None else garments,
        expressions={} if expressions is None else expressions,
    )
    _validate(pack)
    return deepcopy(pack)


class Registry:
    """Explicit per-project registry. Unreferenced packs never alter a build."""

    def __init__(self):
        self._items = {}

    def register(self, pack):
        ref = _validate(pack)
        if ref["id"].casefold() in {k.casefold() for k in self._items}:
            raise ValueError("Extension already registered: " + ref["id"])
        if len(self._items) >= MAX_PACKS:
            raise ValueError(f"Use up to {MAX_PACKS} packs")
        self._items[ref["id"]] = (ref, deepcopy(pack))
        return dict(ref)

    def load(self, path):
        """Read only this caller-selected JSON file. No environment or folder scanning."""
        return self.register(read(path))

    @property
    def registered(self):
        return [dict(ref) for ref, _ in self._items.values()]

    def pack(self, name):
        """An editable copy, never a live reference to registered data."""
        if name not in self._items:
            raise InputError("missing_extension", f"Register {name} first", extension=name)
        return deepcopy(self._items[name][1])

    def revise(
        self, recipe, name, *, vowels=False, cuffs=False, expressions=None, garments=None, adopt=False
    ):
        """Return (new registry, pinned recipe), changing only one pack."""
        from .atelier.pack_edit import edit

        return edit(
            self,
            recipe,
            name,
            vowels=vowels,
            cuffs=cuffs,
            expressions=expressions,
            garments=garments,
            adopt=adopt,
        )

    def save(self, recipe, directory):
        """Copy only the required packs to a fresh directory. Return pinned references."""
        chosen = self.select(recipe)
        if chosen:
            with fresh(directory) as folder:
                for ref, pack in chosen:
                    (folder / (ref["id"] + ".json")).write_bytes(_encode(pack))
        return [ref for ref, _ in chosen]

    def select(self, recipe):
        chosen = []
        used = set()
        vertices = faces = 0
        for need in requirements(recipe.get("extensions", [])):
            name = need["id"]
            item = self._items.get(name)
            problem = ""
            if not item:
                problem = "missing_extension"
            elif need["version"] != item[0]["version"]:
                problem = "extension_version"
            elif "sha256" in need and need["sha256"] != item[0]["sha256"]:
                problem = "extension_content"
            if problem:
                found = item[0] if item else None
                raise InputError(
                    problem,
                    f"{name} {need['version']}: {problem}. Register the matching JSON pack.",
                    required=need,
                    registered=found,
                    extension=name,
                )
            ref, pack = item
            for kind in ("expressions", "garments"):
                for key, value in pack.get(kind, {}).items():
                    ident = (kind, key.casefold())
                    if ident in used:
                        raise ValueError(f"Conflicting {kind} name: {key}")
                    used.add(ident)
                    if kind == "garments":
                        vertices += len(value.get("vertices", []))
                        faces += len(value.get("faces", []))
                        if value["kind"] == "cuff_trim":
                            outfit = recipe.get("outfit", {})
                            if outfit.get("sleeve") == "bolero" or outfit.get("style") in (
                                "sport",
                                "training",
                            ):
                                raise ValueError(f"{name}.{key}: {value['anchor']} requires standard cuffs")
            chosen.append((dict(ref), deepcopy(pack)))
        if (
            vertices > MAX_VERTICES
            or faces > MAX_FACES
            or sum(k == "expressions" for k, _ in used) > MAX_EXPRESSIONS
            or sum(k == "garments" for k, _ in used) > MAX_GARMENTS
        ):
            raise ValueError("Combined extension budget exceeded")
        return chosen


def build(context, recipe, *, registry=None, height=1200, samples=8):
    """Return a new Blender scene and its reproducible construction metadata."""
    from .atelier.stage import make

    return make(context, recipe, registry=registry, height=height, samples=samples)


def hair_sections(context, locks=None, *, posed=False):
    """Actual mesh sections in world metres, including stable child and vertex IDs."""
    from .atelier.strand import snapshot

    return snapshot(context, locks, posed=posed)


def adjust(context, plan, *, preview=False):
    """Preview or apply one named bind-pose pass. Never saves or replaces the file."""
    from .atelier.adjust import apply

    return apply(context, plan, preview=preview)


def retune(context, *, registry, name, expressions):
    """Update named mouth keys on the active character. Returns (registry, recipe, changes)."""
    from .atelier.retune import apply

    return apply(context, registry, name, expressions)


def pose(context, channels):
    """Set the full channel mix on the current character. Unspecified channels go to zero."""
    from .atelier.audit import members
    from .atelier.pose import expression

    arm, _ = members(context.scene)
    expression(arm, channels)
    context.view_layer.update()


def inspect(context, *, poses=True):
    from .atelier.audit import inspect as inspect_scene

    return inspect_scene(context, poses=poses)


def export(scene, path, *, shading="cel", motion=False, split_morphs=False):
    """Export bind geometry and all keys, including registered channels."""
    from pathlib import Path

    from .atelier.game import export as write

    return write(scene, Path(path), shading=shading, motion=motion, split_morphs=split_morphs)


def capture_poses(
    context,
    output,
    *,
    poses=None,
    views=None,
    camera=None,
    size=None,
    trace_locks=None,
    only=None,
    samples=4,
    render=True,
    against=None,
):
    """Shoot named poses through fixed cameras. Restore the original pose, frame and render settings."""
    from .atelier.edits import ARM_POSES
    from .atelier.fitting import capture

    return capture(
        context,
        output,
        poses=ARM_POSES if poses is None else poses,
        views=views,
        camera=camera,
        size=size,
        trace_locks=trace_locks,
        only=only,
        samples=samples,
        render=render,
        against=against,
    )


def capture_frame(context, *, camera=None, frame=None, size=None):
    """Record an uncropped orthographic or perspective render for astra-pins-2."""
    from .atelier.frames import record

    return record(context, camera=camera, frame=frame, size=size)


def pick(context, job):
    """Inspect a list of frame pixels. Does not change the scene or stage edits."""
    from .atelier.audit import read_stage
    from .atelier.frames import select

    return select(context, read_stage(context.scene), job)
