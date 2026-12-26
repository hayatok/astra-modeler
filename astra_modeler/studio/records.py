# SPDX-License-Identifier: GPL-3.0-or-later
"""Local study integrity and replay checks, shared by Blender and the standalone client."""

import hashlib
import json
from pathlib import Path

from ..spec import digest, fingerprint, identifier, integer, keys, number, read, unique
from . import options


def write(path, data):
    with Path(path).open("x", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, allow_nan=False, indent=2)
        fh.write("\n")


def local(folder, name):
    path = Path(folder) / name
    if path.is_symlink() or path.parent.is_symlink() or not path.is_file():
        raise ValueError("Missing or linked file: " + path.name)
    return path


def verified(path, sha):
    if path.stat().st_size > 24 * 1024**2 or digest(path) != sha:
        raise ValueError("File size or hash mismatch: " + path.name)
    return path


def png(path, expected=None, size=None):
    if path.is_symlink() or not path.is_file() or not 32 <= path.stat().st_size <= 12 * 1024**2:
        raise ValueError("Use a local PNG up to 12 MB")
    data = path.read_bytes()
    if not data.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR") or not data.endswith(
        b"\x00\x00\x00\x00IEND\xaeB\x60\x82"
    ):
        raise ValueError("Expected a PNG")
    w, h = [int.from_bytes(data[i : i + 4], "big") for i in (16, 20)]
    if not (1 <= w <= 8192 and 1 <= h <= 8192 and w * h <= 24000000) or (size and (w != size or h != size)):
        raise ValueError("Unexpected image dimensions")
    if expected is not None and hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("Image changed")
    return data


class Study:
    def __init__(self, folder):
        self.folder = Path(folder)
        meta = read(local(self.folder, "studio.json"))
        signature = meta.pop("id", None)
        if meta.get("format") != "astra-studio-1" or signature != fingerprint(meta):
            raise ValueError("Missing or altered study manifest")
        self.id = signature
        self.part = meta["part"]
        if self.part not in options.PARTS:
            raise ValueError("Unknown study topic")
        self.size = integer(meta["size"], 128, 1536, "size")
        self.views = meta["views"]
        if (
            not isinstance(self.views, list)
            or not 1 <= len(self.views) <= 24
            or len(self.views) != len(set(self.views))
        ):
            raise ValueError("Invalid views")
        for view in self.views:
            identifier(view)
        candidates = meta["candidates"]
        if not isinstance(candidates, list) or not 1 <= len(candidates) <= 7:
            raise ValueError("Invalid candidate count")
        unique(candidates)
        if candidates[0]["id"] != "base":
            raise ValueError("Missing baseline")
        self.items = {c["id"]: c for c in candidates}
        self.rows = {}
        self.checks = {}
        self.meta = {**meta, "id": signature}
        number(meta["strength"], 0.05, 1.5, "strength")
        for key, item in self.items.items():
            path = self.folder / key
            if not path.is_dir() or path.is_symlink():
                raise ValueError("Invalid candidate folder")
            files = item["files"]
            keys(files, ("inspection", "project", "recipe"), ("inspection", "project", "recipe"))
            for name, sha in files.items():
                verified(local(path, name + ".json"), sha)
            row = options.single(read(path / "recipe.json"))
            if fingerprint(row) != item["recipe_id"]:
                raise ValueError("Changed recipe")
            self.rows[key] = row
            report = read(path / "inspection.json")
            passed = bool(report["checks"]) and set(report["checks"].values()) == {"pass"}
            if item["passed"] is not passed:
                raise ValueError("Invalid check result")
            self.checks[key] = report
            if key == "base":
                if item["recipe_id"] != meta["source"] or item["patch"] or item["direction"] != 0:
                    raise ValueError("Invalid baseline")
            else:
                d = item["direction"]
                if meta["preset"] is True:
                    if d not in (1, -1) or item["patch"] != options.preset(
                        self.rows["base"], self.part, d * meta["strength"]
                    ):
                        raise ValueError("Unexpected preset")
                elif meta["preset"] is not False or d != 0:
                    raise ValueError("Invalid preset flag")
                if options.proposed(self.rows["base"], self.part, item["patch"]) != row:
                    raise ValueError("Candidate does not replay")
            if set(item["frames"]) != set(self.views):
                raise ValueError("Missing views")
            for shot, frame in item["frames"].items():
                if frame["camera"] != candidates[0]["frames"][shot]["camera"]:
                    raise ValueError("Mismatched views")
                self.image(key, shot)

    def image(self, key, shot):
        frame = self.items[key]["frames"][shot]
        return png(local(self.folder / key, shot + ".png"), frame["sha256"], self.size)
