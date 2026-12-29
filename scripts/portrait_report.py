# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the portrait comparison, preserving the pixels used in the measurements.

Only generation uses Pillow. The archived observations can be re-scored
by the release checker using the standard library.
"""

import argparse
import hashlib
import json
import math
import statistics
import zipfile
from pathlib import Path

from package import ROOT, VERSION

ART = ROOT / "examples/portraits"
EVIDENCE = ROOT / "results/v11"
SUBJECTS = ("Sumire", "Shion", "Hinata", "Ruri")
VARIANTS = ("base", "fit", "trace", "eyes", "finish")
THRESHOLDS = (100, 120, 140)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def archive(z, name, data):
    info = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    z.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def regions(m):
    # Define the windows ONCE on the drawing. Include both eyes in each
    # observation. No detection, rescaling or per-output registration here.
    def rectangle(points, dx, top, bottom):
        xs, ys = zip(*(m[k] for k in points))
        return [
            round(min(xs) - dx),
            round(min(ys) - top),
            round(max(xs) + dx) + 1,
            round(max(ys) + bottom) + 1,
        ]

    eyes, brows = [], []
    for side in (".R", ".L"):
        width = abs(m["inner" + side][0] - m["outer" + side][0])
        eyes.append(
            rectangle(
                [k + side for k in ("inner", "upper", "lower", "outer")],
                0.105 * width,
                0.19 * width,
                0.115 * width,
            )
        )
        brows.append(
            rectangle(
                [k + side for k in ("browIn", "brow", "browOut")],
                0.055 * width,
                0.102 * width,
                0.102 * width,
            )
        )
    return dict(
        eyes=eyes, brows=brows, mouth=[rectangle(["lip", "open", "corner.R", "corner.L"], 15, 16, 16)]
    )


def grayscale(path, boxes):
    from PIL import Image

    with Image.open(path) as image:
        # sRGB luminance proxy in 8-bit display space, before any gallery compression.
        plane = image.convert("RGB").convert("L")
        assert image.size in ((887, 887), (1774, 887))
        return {key: b"".join(plane.crop(r).tobytes() for r in group) for key, group in boxes.items()}


def score(pixels, reference):
    # Exact dark-pixel overlap. Count the intersection and both areas so that
    # errors in darkness, width, position and occlusion all remain visible.
    result = {}
    for level in THRESHOLDS:
        table = bytes(int(v < level) for v in range(256))
        values = {}
        for region, goal in reference.items():
            a = goal.translate(table)
            b = pixels[region].translate(table)
            left, right = map(lambda data: data.count(1), (a, b))
            intersect = sum(x & y for x, y in zip(a, b, strict=True))
            union = left + right - intersect
            values[region] = dict(
                reference=left,
                render=right,
                intersection=intersect,
                union=union,
                iou=round(intersect / union, 6) if union else None,
            )
        result[str(level)] = values
    return result


def marks_error(observed, projection, check):
    by_key = {k: math.dist(v, projection[k]) for k, v in observed.items()}

    def rms(keys):
        return round(math.sqrt(statistics.mean(by_key[k] ** 2 for k in keys)), 6)

    return dict(common=rms(sorted(set(observed) - set(check))), pupils=rms(check))


def means(study):
    result = {}
    for phase in VARIANTS:
        rows = [entry["variants"][phase] for entry in study["subjects"].values()]

        def mean(function):
            return round(statistics.mean(map(function, rows)), 6)

        result[phase] = dict(
            common=mean(lambda r: r["error_px"]["common"]),
            pupils=mean(lambda r: r["error_px"]["pupils"]),
            overlap={
                str(level): {
                    region: mean(lambda r: r["ink"][str(level)][region]["iou"])
                    for region in ("eyes", "brows", "mouth")
                }
                for level in THRESHOLDS
            },
        )
    return result


def collect(source):
    subjects = {}
    with zipfile.ZipFile(EVIDENCE / "regions.zip", "w") as z:
        for name in SUBJECTS:
            drawing = ART / (name + ".png")
            paths = [drawing, *(ART / (name + key + ".json") for key in ("", "-guide", "-details"))]
            base = read(paths[2])["portrait"]
            boxes = regions(base["marks"])
            rows = {}
            ref = grayscale(drawing, boxes)
            for region, data in ref.items():
                archive(z, name + "/drawing/" + region + ".u8", data)
            for phase in VARIANTS:
                folder = source / phase / name
                capture = read(folder / "capture.json")
                result = read(folder / "fit.json")["portrait"]
                guide = read(folder / "guide.json")["portrait"]
                assert capture["camera"] == result["camera"] == guide["camera"]
                assert capture["seed"] == digest(paths[1]) and capture["guide"] == digest(paths[2])
                assert capture["render_samples"] == 8
                assert all(
                    digest(folder / (key + ".png")) == row["sha256"]
                    for key, row in capture["frames"].items()
                )
                assert capture["camera"] == rows.get("base", dict(capture=capture))["capture"]["camera"]
                for key, pair in base["marks"].items():
                    assert pair == guide["marks"][key]
                assert guide["check"] == base["check"]
                pixels = grayscale(folder / "front.png", boxes)
                for region, data in pixels.items():
                    archive(z, name + "/" + phase + "/" + region + ".u8", data)
                projected = result["proposal"]["projected"]
                row = dict(
                    capture=capture,
                    settings=read(folder / "recipe.json")["face"],
                    sampled=guide.get("sampled", []),
                    measured=guide["marks"],
                    projected=projected,
                    error_px=marks_error(base["marks"], projected, base["check"]),
                    ink=score(pixels, ref),
                    limits=result["bounds"],
                    intervals=result["proposal"].get("intervals", []),
                )
                if phase in ("trace", "eyes", "finish"):
                    evidence = read(folder / "trace.json")
                    assert evidence["source_sha256"] == digest(drawing)
                    assert set(row["sampled"]) == set(evidence["added"])
                    row["skipped"] = evidence["skipped"]
                if phase == "finish":
                    row["blender_file"] = digest(folder / "model.blend")
                    row["glb"] = digest(folder / "model.glb")
                    audit = read(folder / "audit.json")
                    assert audit["passed"] and not audit["errors"]
                    row["audit"] = {k: audit[k] for k in ("passed", "meshes", "triangles", "errors")}
                rows[phase] = row
            subjects[name] = dict(
                role="new drawing after design freeze" if name == "Ruri" else "development",
                inputs={f.name: digest(f) for f in paths},
                regions=boxes,
                holdout=base["check"],
                variants=rows,
            )
    study = dict(
        version=VERSION,
        baseline="0.10.0",
        baseline_sha256=digest(ROOT / "dist/astra_modeler-0.10.0.zip"),
        method="New scenes from identical input recipes, fixed camera and light. RMS on 26 shared fitting marks and two reserved pupils. Ink IoU on original 8-bit grayscale windows, thresholds 100, 120 and 140. Means have equal subject weights. No aesthetic score.",
        regions_sha256=digest(EVIDENCE / "regions.zip"),
        subjects=subjects,
    )
    study["means"] = means(study)
    (EVIDENCE / "study.json").write_text(
        json.dumps(study, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(study["means"], indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    collect(parser.parse_args().source)
