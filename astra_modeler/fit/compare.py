# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare two independent baselines without running the optimizer or editing either source."""

from ..observe import dump, fresh
from ..spec import digest, fingerprint, identifier, read, unique
from ..studio.records import local
from .viewer import write


def baseline(folder):
    report = read(local(folder, "fit.json"))
    if report.get("format") != "astra-fit-report-1" or report.get("id") != fingerprint(
        {k: v for k, v in report.items() if k != "id"}
    ):
        raise ValueError("Fit report is incomplete or changed")
    item = report["candidates"][0]
    if item["id"] != "base" or item["recipe_id"] != report["source"]:
        raise ValueError("Use a Fit report with an original baseline")
    unique(report["targets"])
    files = ["pieces.json"] + [
        identifier(ref) + "." + kind + ".png"
        for ref in report["frames"]
        for kind in ("ids", "crop", "preview")
    ]
    for t in report["targets"]:
        files.extend(t["id"] + "." + kind + ".png" for kind in ("ref", "valid", "mask", "model"))
    for key in files:
        path = local(folder / "base", key)
        if path.stat().st_size > 32 * 1024 * 1024 or digest(path) != item["files"].get(key):
            raise ValueError("Missing or changed comparison asset: " + key)
    return report


def compatible(left, right):
    for key in ("stamp", "guide", "frames", "targets", "limits", "corrections"):
        if left[key] != right[key]:
            raise ValueError("The measurement conditions changed: " + key)
    a, b = (r["candidates"][0] for r in (left, right))
    for t in left["targets"]:
        for kind in ("ref", "valid", "mask"):
            file = t["id"] + "." + kind + ".png"
            if a["files"][file] != b["files"][file]:
                raise ValueError(
                    "The reference pixels or extracted masks differ. Re-run with the same settings."
                )


def pair(left, right):
    compatible(left, right)
    a, b = (r["candidates"][0] for r in (left, right))
    changes = {}
    for t in left["targets"]:
        key = t["id"]
        old, new = a["targets"][key], b["targets"][key]
        changes[key] = {
            metric: new[metric] - old[metric]
            if old[metric] is not None and new[metric] is not None
            else None
            for metric in ("iou", "center_px", "contour_px", "p95_px", "f1")
        }
    data = {
        k: left[k]
        for k in ("part", "guide", "frames", "targets", "limits", "corrections", "stamp", "edited")
    }
    data.update(
        format="astra-fit-pair-1",
        mode="pair",
        changes=changes,
        stop="measurement_only",
        inputs=[
            {k: r[k] for k in ("id", "source", "backend", "blender", "stage", "stage_frame")}
            for r in (left, right)
        ],
        candidates=[dict(a, id="before"), dict(b, id="after")],
    )
    return data


def compare(before, after, out):
    left, right = baseline(before), baseline(after)
    if bool(left["stage"]) != bool(right["stage"]):
        raise ValueError("Choose two rebuilt recipes or two saved stages")
    data = pair(left, right)
    changes = data["changes"]
    data["id"] = fingerprint(data)
    with fresh(out) as folder:
        dump(folder / "pair.json", data)
        write(folder, data, roots=[before / "base", after / "base"])
    return dict(
        review=str(out / "index.html"), comparison=str(out / "pair.json"), id=data["id"], changes=changes
    )
