# SPDX-License-Identifier: GPL-3.0-or-later
"""Read only the selected, registered image. Never infer approval from an image path."""

from ..registration import reference_arrays
from ..spec import boolean_flags, digest, keys
from .briefs import NORMALS

IMAGE = {"id", "crop", "background", "threshold", "components", "allow_generated"}


def load(project, config, normal=False):
    boolean_flags(config, "allow_generated")
    key = config["id"]
    ref = next((r for r in project.refs if r["id"] == key), None)
    if not ref or project.status(ref) != "accepted":
        raise ValueError("Review the reference before using it: " + str(key))
    generated = ref.get("trust") == "generated"
    if generated and config.get("allow_generated") is not True:
        raise ValueError("Generated reference. Inspect it and explicitly set allow_generated for " + key)
    source = ref.get("kind", "")
    if normal and generated and source not in NORMALS:
        raise ValueError("Choose a camera-space normal reply for " + key)
    if normal and source in ("face_pair", "turnaround", "without_accessory", "base_layer"):
        raise ValueError("Choose a normal image rather than a color drawing")
    if source in ("normal_sheet", "face_pair", "turnaround", "without_accessory", "base_layer") and not (
        config.get("crop") or ref.get("crop")
    ):
        raise ValueError("Select one map panel using crop")
    data = dict(ref)
    if "crop" in ref and "crop" in config and ref["crop"] != config["crop"]:
        a, b, w, h = ref["crop"]
        crop = config["crop"]
        if not isinstance(crop, list) or len(crop) != 4 or not all(type(v) is int for v in crop):
            raise ValueError("Use integer crop coordinates [x,y,width,height]")
        u, v, r, s = crop
        if u < a or v < b or u + r > a + w or v + s > b + h or ref.get("mask"):
            raise ValueError("Use a subregion of the registered panel without a separate mask")
    for k in ("crop", "background", "threshold", "components"):
        if k in config:
            data[k] = config[k]
    if normal or source in NORMALS:
        data.setdefault("background", "black")
        data.setdefault("threshold", 38)
        data.setdefault("components", "all")
    rgb, mask = reference_arrays(project, data)
    if min(mask.shape) < 2:
        raise ValueError("Choose an image region at least two pixels across")
    stamp = dict(
        id=key,
        kind=source or "source",
        trust=ref.get("trust", "original"),
        sha256=digest(project.asset(ref)),
        dimensions=list(mask.shape[::-1]),
        crop=data.get("crop"),
    )
    return rgb, mask, stamp


def validate(config, extra=()):
    keys(config, IMAGE | set(extra), ("id",), "image panel")
