# SPDX-License-Identifier: GPL-3.0-or-later
"""Small, inert JSON projects. IDs can be used as filenames, display labels cannot."""

import fnmatch
import hashlib
import json
import math
import re
from pathlib import Path

VERSION = "astra-project-1"
SECTIONS = ("parts", "references", "checks", "review", "links", "requests", "features")
TOP_KEYS = {"format", "subject", "description", "language", "coverage", *SECTIONS}


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,62}", value):
        raise ValueError(f"Use a short ID with letters, digits, hyphens or underscores: {value!r}")
    if value.upper() in {
        "AUX",
        "PRN",
        "CON",
        "NUL",
        *(f"COM{x}" for x in range(10)),
        *(f"LPT{x}" for x in range(10)),
    }:
        raise ValueError(f"Reserved ID: {value}")
    return value


def integer(n, low, high, name):
    if type(n) is not int or not low <= n <= high:
        raise ValueError(f"{name} must be an integer from {low} to {high}")
    return n


def boolean_flags(data, *fields):
    """JSON false, not the text 'false'. A nonempty string is truthy in Python."""
    for key in fields:
        if key in data and type(data[key]) is not bool:
            raise ValueError(f"{key} must be a JSON boolean (true or false)")


def number(n, low=-1e9, high=1e9, name="value"):
    if type(n) not in (int, float) or not math.isfinite(n) or not low <= n <= high:
        raise ValueError(f"{name} must be finite and between {low} and {high}")
    return float(n)


def vector(value, n=3, name="vector"):
    if not isinstance(value, (list, tuple)) or len(value) != n:
        raise ValueError(f"{name} needs {n} numbers")
    return [number(x, name=name) for x in value]


def keys(data, allowed, required=(), location="field"):
    if not isinstance(data, dict):
        raise ValueError(f"Expected an object for {location}")
    unknown = set(data).difference(allowed)
    missing = set(required).difference(data)
    if unknown or missing:
        raise ValueError(f"{location}: unknown keys {sorted(unknown)}, missing {sorted(missing)}")
    return data


def unique(items):
    seen = set()
    for item in items:
        name = identifier(item.get("id"))
        if name.lower() in seen:
            raise ValueError(f"Duplicate ID: {name}")
        seen.add(name.lower())


def _pairs(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate JSON key. Use an array for repeated entries.")
    return obj


def read(path):
    path = Path(path)
    if path.stat().st_size > 32 * 1024 * 1024:
        raise ValueError(f"Project or recipe too large: {path}")
    data = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_pairs)
    json.dumps(data, allow_nan=False)
    if not isinstance(data, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return data


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def fingerprint(data):
    return hashlib.sha256(
        json.dumps(data, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


class Project:
    """Scene-independent recipe. Exact names take precedence over wildcards.

    Use @part to reference a semantic group, #collection for a collection,
    =name to force a literal object name, and * or ? for matching.
    """

    def __init__(self, data=None, root=None):
        self.root = Path(root or ".").resolve()
        self.data = dict(data) if data is not None else {}
        keys(self.data, TOP_KEYS, location="project")
        if self.data.setdefault("format", VERSION) != VERSION:
            raise ValueError(f"Unsupported project format. Use {VERSION}.")
        if "coverage" in self.data:
            if not isinstance(self.data["coverage"], dict):
                raise ValueError("coverage must be an object")
            boolean_flags(self.data["coverage"], "allow_isolation")
        for k in SECTIONS:
            kind = dict if k in ("parts", "features") else list
            if not isinstance(self.data.setdefault(k, kind()), kind):
                raise ValueError(f"Invalid {k} in project")
        self.parts = {}
        for key, raw in self.data["parts"].items():
            identifier(key)
            rule = raw if isinstance(raw, dict) else {"objects": raw}
            keys(
                rule,
                [
                    "objects",
                    "label",
                    "priority",
                    "coverage",
                    "isolate",
                    "description",
                    "optional",
                    "views",
                    "features",
                    "request",
                ],
                ["objects"],
                f"part {key}",
            )
            boolean_flags(rule, "coverage", "isolate", "optional")
            self.parts[key] = rule
        unique([{"id": k} for k in self.parts])
        self.refs = self.data["references"]
        unique(self.refs)
        for ref in self.refs:
            keys(
                ref,
                [
                    "id",
                    "image",
                    "sha256",
                    "description",
                    "crop",
                    "view",
                    "center",
                    "scale",
                    "anchors",
                    "landmarks",
                    "background",
                    "mask",
                    "mask_sha256",
                    "threshold",
                    "components",
                    "trust",
                    "status",
                    "scope",
                    "isolated",
                    "features",
                    "request",
                    "notes",
                    "kind",
                    "tolerance",
                    "fit",
                    "edges",
                    "dimensions",
                    "camera_confirmed",
                    "sources",
                    "purpose",
                ],
                ["id", "image"],
                "reference",
            )
            boolean_flags(ref, "isolated", "camera_confirmed")
            if ref.get("trust", "original") not in ("original", "approved", "generated"):
                raise ValueError("trust must be original, approved or generated")
            if ref.get("status", self.status(ref)) not in ("accepted", "pending", "rejected"):
                raise ValueError("Invalid reference status")
            if ref.get("purpose", "measurement") not in ("measurement", "structure"):
                raise ValueError("Reference purpose must be structure or measurement")
            self.scope(ref)
        if self.data.get("language", "ja") not in ("ja", "en"):
            raise ValueError("Use 'ja' or 'en' for language")

    @classmethod
    def load(cls, path):
        return cls(read(path), Path(path).resolve().parent) if path else cls()

    @staticmethod
    def status(ref):
        return ref.get("status", "pending" if ref.get("trust") == "generated" else "accepted")

    @classmethod
    def measurable(cls, ref):
        """Use the same gate for marker consistency and image-to-mesh comparisons."""
        if ref.get("kind") == "face_pair" and not ref.get("crop"):
            return False
        if ref.get("kind") in ("normal", "normal_sheet"):
            return False
        if cls.status(ref) != "accepted":
            return False
        if ref.get("trust") == "generated":
            return ref.get("camera_confirmed") is True and ref.get("purpose") == "measurement"
        return ref.get("purpose", "measurement") == "measurement"

    def scope(self, ref):
        parts = ref.get("scope", [])
        if isinstance(parts, str):
            parts = [parts]
        if not isinstance(parts, list) or set(parts) - self.parts.keys():
            raise ValueError(f"Unknown parts in reference scope: {parts}")
        return parts

    def label(self, part):
        return self.parts[part].get("label", part)

    def asset(self, ref, field="image", verify=True):
        value = ref[field]
        if not isinstance(value, str) or not value.strip() or "://" in value:
            raise ValueError("Only local image files are supported.")
        path = (self.root / Path(value).expanduser()).resolve()
        if not path.is_file():
            raise FileNotFoundError(path)
        checksum = ref.get("sha256" if field == "image" else field + "_sha256")
        if verify and checksum and digest(path) != checksum:
            raise ValueError(f"{ref['id']}: {field} changed. Register a new reference.")
        return path


class Index:
    """Selectors are strict by default to prevent a partially specified edit."""

    def __init__(self, context, project=None):
        if context.mode != "OBJECT":
            raise ValueError("Switch to Object Mode first")
        self.context = context
        self.project = project or Project()
        context.view_layer.update()
        self.all = {
            o.name: o
            for o in context.view_layer.objects
            if o.type == "MESH" and o.visible_get(view_layer=context.view_layer)
        }
        self.names = sorted(self.all)
        self._collections = {}

    def _collection(self, key):
        if key not in self._collections:
            import bpy

            collection = bpy.data.collections.get(key)
            self._collections[key] = (
                [o.name for o in collection.all_objects if o.name in self.all] if collection else []
            )
        return self._collections[key]

    def resolve(self, selectors=None, *, allow_empty=False, stack=()):
        if selectors is None:
            if not self.names and not allow_empty:
                raise ValueError("No visible meshes")
            return self.names.copy()
        if isinstance(selectors, str):
            selectors = [selectors]
        if not isinstance(selectors, (list, tuple)) or not selectors:
            raise ValueError("Use one or more mesh selectors")
        names = set()
        for key in selectors:
            if not isinstance(key, str) or not key:
                raise ValueError("Empty or invalid mesh selector")
            optional = False
            if key.startswith("@"):
                part = key[1:]
                if part in stack or len(stack) > 32:
                    raise ValueError("Cyclic group: " + key)
                if part not in self.project.parts:
                    raise ValueError(f"Unknown part: {key}")
                rule = self.project.parts[part]
                optional = rule.get("optional", False) and allow_empty
                hits = self.resolve(rule["objects"], allow_empty=optional, stack=(*stack, part))
            elif key.startswith("#"):
                hits = self._collection(key[1:])
            elif key.startswith("="):
                hits = [key[1:]] if key[1:] in self.all else []
            elif key in self.all:
                hits = [key]
            elif "*" in key or "?" in key:
                hits = fnmatch.filter(self.names, key)
            else:
                hits = []
            if not hits and not (allow_empty or optional):
                raise ValueError(f"Selector matches no visible mesh: {key}")
            names.update(hits)
        if not names and not allow_empty:
            raise ValueError(f"Empty group: {selectors}")
        return sorted(names)

    def one(self, name):
        if name is None:
            raise ValueError("A single mesh is required")
        hits = self.resolve(name)
        if len(hits) != 1:
            raise ValueError(f"Select exactly one mesh for {name}")
        return self.all[hits[0]]

    def inventory(self):
        entries = []
        for name in self.names:
            o = self.all[name]
            entries.append(
                dict(
                    name=name,
                    vertices=len(o.data.vertices),
                    faces=len(o.data.polygons),
                    collections=sorted(m.name for m in o.users_collection),
                    modifiers=[m.type for m in o.modifiers],
                    materials=[m.name for m in o.data.materials if m],
                )
            )
        return dict(
            meshes=entries,
            count=len(entries),
            parts={key: self.resolve("@" + key, allow_empty=True) for key in self.project.parts},
        )
