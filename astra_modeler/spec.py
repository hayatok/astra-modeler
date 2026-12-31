# SPDX-License-Identifier: GPL-3.0-or-later
"""Inert JSON and numeric validation for Atelier files."""

import hashlib
import json
import math
import re
from pathlib import Path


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


def _pairs(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate JSON key. Use an array for repeated entries.")
    return obj


MAX_JSON_BYTES = 32 * 1024 * 1024


def read(path):
    path = Path(path)
    if path.stat().st_size > MAX_JSON_BYTES:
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


def collection_name(name):
    if not isinstance(name, str) or not re.fullmatch(r"[\w-]{1,22}", name) or len(name.encode()) > 25:
        raise ValueError("Use 1 to 22 letters, digits, _ or - (up to 25 UTF-8 bytes) for a character name")
    return "Astra." + name


class InputError(ValueError):
    """One bounded, JSON-serializable diagnostic for CLI, UI and API callers."""

    def __init__(self, code, message, **details):
        super().__init__(message)
        self.issue = dict(code=code, message=message, **details)
