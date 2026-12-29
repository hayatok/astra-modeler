# SPDX-License-Identifier: GPL-3.0-or-later
"""Reduce one full comparison run to small, independently checkable measurements."""

import argparse
import hashlib
import io
import json
import statistics
import zipfile
from pathlib import Path

import atelier_masks
from atelier_examples import ALL, INPUTS, NAMES
from package import DIST, EXT, ROOT, SKILL, VERSION

ORDER = ("front", "side", "back")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def verify_study(recorded_hash):
    """The full five-character study used the frozen candidate. Keep its identity explicit."""
    frozen = INPUTS / "challenge/frozen" / SKILL.name
    if recorded_hash == digest(frozen):
        print("Archived comparison uses the frozen candidate", recorded_hash)
        return
    verify_renderer(SKILL, recorded_hash)


def verify_renderer(package, recorded_hash):
    """Accept an exact capture ZIP or prove that only the documented typo changed.

    Old provenance is immutable. Never replace the recorded SHA with the release
    SHA or exclude a file from comparison, including the manual itself.
    """
    if digest(package) == recorded_hash:
        return
    if package not in (EXT, SKILL):
        raise ValueError("Unexpected capture package")
    with zipfile.ZipFile(ROOT / "results/v10/capture-inputs.zip") as evidence:
        payload = evidence.read(package.name)
    if hashlib.sha256(payload).hexdigest() != recorded_hash:
        raise ValueError("Unrecognized capture hash for " + package.name)
    with zipfile.ZipFile(io.BytesIO(payload)) as original, zipfile.ZipFile(package) as current:
        first, second = original.namelist(), current.namelist()
        if first != second or len(first) != len(set(first)):
            raise ValueError("Missing, additional or repeated member in " + package.name)
        edits = [k for k in first if original.read(k) != current.read(k)]
        if len(edits) != 1 or Path(edits[0]).name != "ATELIER-ja.md":
            raise ValueError("Capture programs differ from the distribution")
        old = original.read(edits[0])
        error = "ユラの 12 本の軸".encode()
        fixed = "ユラの 14 本の軸".encode()
        if old.count(error) != 1 or old.replace(error, fixed) != current.read(edits[0]):
            raise ValueError("Unverified manual change")
    print("Capture and distribution identical except for the guide count", package.name)


def data(folder, name):
    return read(folder / (name + ".json"))


def renders(folder):
    capture = data(folder, "handoff")
    items = capture["renders"]
    for item in items:
        assert digest(folder / item["file"]) == item["sha256"]
    return {item["view"]: item for item in items}


def worst_eye(path):
    eyes = data(path, "audit")["poses"]["current"]["hair"]["iris_covered"]
    return max(
        (dict(angle=int(a), eye=k, **v) for a, pair in eyes.items() for k, v in pair.items()),
        key=lambda entry: entry["fraction"],
    )


def measurements(path, layout):
    records = data(path, "comparison")
    assert records["input_sha256"] == layout["input_sha256"]
    output = {}
    for view in ORDER:
        row = records["views"][view]
        control = layout["views"][view]
        assert row["registration"] == control["registration"]
        assert row["canvas_origin"] == control["canvas_origin"]
        assert row["origin"] == control["origin"]
        assert row["reference_pixels"] == control["reference_pixels"]
        assert row["contour"]["tolerance_px"] == control["contour"]["tolerance_px"]
        assert not row["cropped"] and not row["reference_at_edge"], (path, view)
        assert digest(path / (view + "-aligned.png")) == row["aligned_sha256"]
        output[view] = {
            k: row[k]
            for k in (
                "iou",
                "aligned_sha256",
                "registration",
                "bands",
                "contour",
                "origin",
                "reference_at_edge",
                "padding_px",
                "model_outside_crop_px",
                "reference_pixels",
                "model_pixels",
            )
        }
    return output


def portrait(folder, image):
    out = []
    for path in ("portrait-before", "portrait-after"):
        sub = folder / path
        record = data(sub, "comparison")
        assert record["input_sha256"] == image and data(sub, "audit")["passed"]
        item = record["portrait"]
        assert digest(sub / "closeup-aligned.png") == item["aligned_sha256"]
        out.append(
            {
                k: item[k]
                for k in (
                    "registration",
                    "fit",
                    "holdout",
                    "rms_px",
                    "holdout_rms_px",
                    "camera",
                    "gaze",
                    "per_mark",
                    "crop",
                )
            }
        )
    before, after = out
    for key in ("registration", "fit", "holdout", "camera", "crop"):
        assert before[key] == after[key]
    assert not (set(before["fit"]) & set(before["holdout"]))
    rev = data(folder / "portrait-after", "revision")
    return dict(before=before, after=after, paired_views=[item["view"] for item in rev["pairs"]])


def compare_fringe(folder):
    """Test a planned change at fixed body, pose, illumination and framing."""
    before, after = folder / "fringe-before", folder / "fringe-after"
    initial, plan = folder / "hair-start", folder / "plan"
    a, b = (data(d, "recipe") for d in (before, after))
    assert a == data(initial, "recipe")
    assert b == data(initial, "fringe-option") == data(plan, "recipe")
    assert {**a, "locks": {**a["locks"], "Center": b["locks"]["Center"]}} == b
    assert a["locks"]["Center"] != b["locks"]["Center"]
    first, second = (data(d, "hair") for d in (before, after))
    assert first == data(initial, "hair") and second == data(plan, "hair")
    keys = first["clumps"].keys()
    changed = sorted(k for k in keys if first["clumps"][k] != second["clumps"][k])
    assert keys == second["clumps"].keys() and changed == ["Center", "TipCenter"]
    assert first["clumps"]["Center"]["path"][0] == second["clumps"]["Center"]["path"][0]
    change = data(after, "revision")
    left, right = renders(before), renders(after)
    assert set(left) == set(right) == {"face", "quarter", "reverse", "profile", "opposite"}
    assert not change["skipped"] and {v["view"] for v in change["pairs"]} == set(left)
    frames = {}
    for view in sorted(left):
        x, y = left[view], right[view]
        assert x["projection_id"] == y["projection_id"] and x["size"] == y["size"]
        assert digest(after / ("before-" + x["file"])) == x["sha256"]
        frames[view] = dict(projection=x["projection_id"], before=x["sha256"], after=y["sha256"])
    report = dict(changed=changed, views=frames)
    sight = data(initial, "handoff")["eye_clearance"]
    for tag, source, forecast in (
        ("before", before, sight["predicted"]),
        ("after", after, sight["option"]["after"]),
    ):
        audit = data(source, "audit")
        assert audit["passed"] and not audit["review"]
        eyes = audit["poses"]["current"]["hair"]["iris_covered"]
        for angle, pair in eyes.items():
            for side, item in pair.items():
                estimate = forecast[angle][side]
                assert all(item[k] == estimate[k] for k in ("samples", "fraction"))
                assert item["by_piece"] == {"Hair." + k: n for k, n in estimate["by_piece"].items()}
        report[tag] = dict(recipe=digest(source / "recipe.json"), eyes=eyes)
    return report


def examine(name, folder):
    model = folder / "model"
    plan = folder / "plan"
    views = renders(model)
    assert set(views) == set(ALL)
    audit = data(model, "audit")
    assert audit["passed"] and not audit["missing_pieces"]
    assert not audit["unavailable_poses"]
    poses = {}
    for tag, frames in (("wave", 3), ("bend", 3), ("present", 4)):
        p = folder / tag
        assert data(p, "audit")["passed"] and len(renders(p)) == frames
        poses[tag] = list(renders(p))
    assert data(model, "hair") == data(plan, "hair")
    design = data(plan, "hair")
    export = data(model, "export")
    assert export["animated"] and not export["skipped"]
    assert (model / "model.glb").stat().st_size == export["bytes"]
    row = dict(
        design_id=design["plan_id"],
        initial_recipe=digest(INPUTS / (name.lower() + ".json")),
        review=audit["review"],
        clumps=design["counts"],
        worst_iris=worst_eye(model),
        body=audit["body"],
        rig=audit["rig"],
        meshes=audit["meshes"],
        triangles=audit["triangles"],
        export=export,
        postures=poses,
        posts={k: v["checked_posts"] for k, v in audit["poses"].items()},
        area_ratios={k: v["section_area_ratio"] for k, v in audit["poses"].items()},
        hashes={
            filename: digest(model / filename)
            for filename in ("recipe.json", "model.blend", "model.glb", "hair.json", "model.html")
        },
    )
    if name == "Mei":
        return row
    ref = data(model, "comparison")
    image = digest(INPUTS / (name + ".png"))
    assert ref["input_sha256"] == image
    outline = data(model, "outline")
    assert all(set(outline[key]["outline"]) == {"front", "side"} for key in ("before", "after"))
    stages = {}
    for phase in ("unfitted", "marks", "model"):
        root = folder / phase
        assert data(root, "audit")["passed"] and data(root, "hair") == design
        stages[phase] = measurements(root, ref)
    old = folder / "legacy"
    stages["v09"] = measurements(old, ref)
    row["legacy"] = data(old, "legacy")
    row["initial_legacy_recipe"] = digest(INPUTS / (name.lower() + "-v09.json"))
    matched = data(folder / "matched", "capture")
    assert matched["source"] == digest(folder / "legacy.blend")
    assert matched["fit_recipe"] == digest(model / "recipe.json")
    for key, item in matched["views"].items():
        assert digest(folder / "matched" / (key + ".png")) == item["sha256"]
        for k in ("yaw", "pitch"):
            assert item[k] == views[key][k]
    row["matched"] = dict(
        blender=matched["blender"], old_source=matched["source"], views=list(matched["views"])
    )
    if name == "Yura":
        stages["initial"] = measurements(folder / "initial", ref)
        row["unlifted"] = worst_eye(folder / "fringe-before")
        row["fringe_trial"] = compare_fringe(folder)
        row["svg"] = {k: digest(INPUTS / k) for k in ("moon.svg", "yura-locks.svg")}
    marks = data(folder / ("hair-start" if name == "Yura" else "plan"), "fit")
    row.update(
        image_sha256=image,
        guide_sha256=digest(INPUTS / (name.lower() + "-guide.json")),
        portrait_sha256=digest(INPUTS / (name.lower() + "-portrait.json")),
        shape=stages,
        marks_rms_per_1000=[
            marks["before"]["rms_per_1000"],
            marks["proposal"]["rms_per_1000"],
            outline["after"]["marks_rms"],
        ],
        adjusted_controls=outline["adjustments"],
        portrait=portrait(folder, image),
    )
    return row


def summary(rows):
    def average(phase, view, names):
        return statistics.fmean(rows[name]["shape"][phase][view]["iou"] for name in names)

    def aggregate(phases, names):
        return {phase: {k: average(phase, k, names) for k in ORDER} for phase in phases}

    return {
        "matched_four": aggregate(("v09", "model"), [n for n in NAMES if n != "Mei"]),
        "fit_four": aggregate(("unfitted", "marks", "model"), [n for n in NAMES if n != "Mei"]),
    }


def main(source, output):
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    meta = data(source, "study")
    assert meta["version"] == VERSION
    verify_renderer(SKILL, meta["skill"])
    assert meta["baseline"] and not meta["quick"] and set(meta["characters"]) == set(NAMES)
    rows = {name: examine(name, source / name) for name in NAMES}
    report = dict(
        study=meta,
        legacy_sha256=digest(DIST / "astra_modeler-0.9.0.zip"),
        characters=rows,
        mean_iou=summary(rows),
    )
    archive = output.with_name("masks.zip")
    if output.exists():
        raise FileExistsError(output)
    atelier_masks.pack(archive, source, rows)
    guides = {n: read(INPUTS / (n.lower() + "-guide.json")) for n in rows if "shape" in rows[n]}
    atelier_masks.verify(archive, rows, guides)
    report["masks_sha256"] = digest(archive)
    with output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, allow_nan=False, indent=2)
        stream.write("\n")
    print(json.dumps(report["mean_iou"], indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    main(args.source, args.output)
