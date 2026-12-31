# SPDX-License-Identifier: GPL-3.0-or-later
"""Prepare a new costume/voice revision without Blender or rebuilding any mesh."""

import json
from copy import deepcopy

from ..api import FORMAT, Registry, requirements
from ..observe import fresh
from ..spec import MAX_JSON_BYTES, InputError, fingerprint, read
from .settings import resolve

# Mouth level and brows stay those of the character. Values are editable targets.
VOWELS = {
    "Vowel.A": (0.88, 0.97, 0.75, 0.55),
    "Vowel.I": (0.24, 1.16, 0.79, 0.78),
    "Vowel.U": (0.38, 0.62, 0.83, 0.10),
    "Vowel.E": (0.51, 1.14, 0.81, 0.72),
    "Vowel.O": (0.79, 0.66, 0.76, 0.32),
}
VOICE = ("mouth", "mouth_width", "mouth_shape", "smile")


def _bump(version):
    major, minor, patch = map(int, version.split("."))
    if patch == 999999:
        raise ValueError("Choose a new minor or major pack version")
    return f"{major}.{minor}.{patch + 1}"


def edit(registry, recipe, name, *, vowels, cuffs, expressions, garments, adopt):
    """Return a private revision and pinned recipe. Never change an input object."""
    source = deepcopy(recipe)
    refs = requirements(source.get("extensions", []))
    current = {ref["id"]: ref for ref in registry.registered}
    old = next((r for r in refs if r["id"] == name), None)
    # An explicitly adopted file may replace this single reference. All other
    # registered dependencies must still match their pinned versions and contents.
    incoming = current.get(name)
    changed_file = bool(old and incoming and any(old[k] != incoming[k] for k in old))
    if adopt and not incoming:
        raise ValueError(f"{name}: register the edited JSON file first")
    if old and adopt:
        refs[refs.index(old)] = incoming
    if incoming and not old:
        refs.append(incoming)
    source["extensions"] = refs
    items = {ref["id"]: pack for ref, pack in registry.select(source)}
    data = items.get(name)
    if data is None:
        data = dict(format=FORMAT, id=name, version="1.0.0")
    before = fingerprint(data)
    existing_fields = set(data)
    voices = data.setdefault("expressions", {})
    dress = data.setdefault("garments", {})
    if vowels:
        for key, row in VOWELS.items():
            voices.setdefault(key, dict(zip(VOICE, row)))
    if cuffs:
        for side in ("R", "L"):
            dress.setdefault(
                "Braid." + side,
                dict(
                    kind="cuff_trim",
                    anchor=f"Arm.{side}.Cuff",
                    role="gold",
                    radius=1.3,
                    position=0.52,
                    check_against=["Body.Skin"],
                ),
            )
    for label, updates in (expressions or {}).items():
        voices.setdefault(label, {}).update(deepcopy(updates))
    for label, updates in (garments or {}).items():
        if label not in dress and "kind" not in updates:
            raise ValueError(f"{name}.{label}: add this garment before adjusting it")
        dress.setdefault(label, {}).update(deepcopy(updates))
    for key in ("expressions", "garments"):
        if not data[key] and key not in existing_fields:
            del data[key]
    if incoming and (before != fingerprint(data) or changed_file and old["version"] == incoming["version"]):
        data["version"] = _bump(data["version"])
    result = Registry()
    # Keep unrelated registered packs available to other drafts in the session.
    for ref in registry.registered:
        key = ref["id"]
        result.register(data if key == name else registry.pack(key))
    if not incoming:
        result.register(data)
    after = {ref["id"]: ref for ref in result.registered}
    ids = [r["id"] for r in refs]
    if name not in ids:
        ids.append(name)
    source["extensions"] = [after[k] for k in ids]
    result.select(resolve(source, preflight=True))
    return result, source


def _edits(rows, section):
    result = {}
    for name, *changes in rows or []:
        if not changes:
            raise ValueError(f"{name}: specify one or more CONTROL=VALUE pairs")
        entry = result.setdefault(name, {})
        for change in changes:
            key, _, value = change.partition("=")
            if not value or not key or key in entry:
                raise ValueError(f"{name}: provide each field once as CONTROL=VALUE")
            if section == "garments" and key in ("role", "anchor", "kind", "weights", "space"):
                entry[key] = value
            else:
                entry[key] = float(value)
    return result


def run(args):
    from .landmarks import guide
    from .preflight import check_files, register, version

    check_files(args)
    original = read(args.recipe)
    resolve(original, preflight=True)
    if args.guide:
        guide(read(args.guide))
    registry = register(args.extension)
    used = {r["id"] for r in original.get("extensions", [])}
    unused = {r["id"] for r in registry.registered} - used - {args.pack}
    if unused:
        raise InputError("unused_extension", "Choose one pack to attach", unused=sorted(unused))
    revised, recipe = registry.revise(
        original,
        args.pack,
        vowels=args.vowels,
        cuffs=args.cuffs,
        adopt=args.adopt,
        expressions=_edits(args.expression, "expressions"),
        garments=_edits(args.garment, "garments"),
    )
    raw = json.dumps(recipe, ensure_ascii=False, allow_nan=False, indent=2).encode()
    if len(raw) > MAX_JSON_BYTES:
        raw = json.dumps(recipe, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
        if len(raw) > MAX_JSON_BYTES:
            raise ValueError("Recipe exceeds the JSON size limit")
    out = args.output.resolve()
    with fresh(out) as folder:
        (folder / "recipe.json").write_bytes(raw)
        refs = revised.save(recipe, folder / "extensions")
        if args.guide:
            (folder / "guide.json").write_bytes(args.guide.read_bytes())
    next_args = ["--recipe", str(out / "recipe.json")]
    for ref in refs:
        next_args.extend(["--extension", str(out / "extensions" / (ref["id"] + ".json"))])
    if args.guide:
        next_args.extend(["--guide", str(out / "guide.json")])
    target = next(r for r in refs if r["id"] == args.pack)
    previous = next((r for r in original.get("extensions", []) if r["id"] == args.pack), None)
    pack = revised.pack(args.pack)
    return dict(
        ok=True,
        version=version(),
        blender_started=False,
        output=str(out),
        previous=previous,
        extension=target,
        changed=previous != target,
        expressions=list(pack.get("expressions", {})),
        garments=list(pack.get("garments", {})),
        atelier_args=next_args,
    )
