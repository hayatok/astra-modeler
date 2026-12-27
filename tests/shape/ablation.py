# SPDX-License-Identifier: GPL-3.0-or-later
"""Exploratory, matched ablation of the contour response. Isolated copy, no add-on settings."""

import argparse
import gzip
import hashlib
import json
import shutil
import zipfile
from pathlib import Path

from analysis import output, read
from replay import RESULTS, check_case, rows
from score import measure, summary

FIELD = """    f = precise_l2(cv, 1 - a) - precise_l2(cv, a)
    f += a.astype(np.float32) - 0.5
    return cv.GaussianBlur(f, (5, 5), 0.82)"""
BLUR = """    sigma = 2.0
    occupancy = cv.GaussianBlur(a.astype(np.float32), (13, 13), sigma)
    return (0.5 - occupancy) * float(sigma * np.sqrt(2 * np.pi))"""


def control(source):
    assert source.count(FIELD) == 1
    return source.replace(FIELD, BLUR)


def signature(blob):
    return hashlib.sha256(blob).hexdigest()


def prepare(package, original, dest):
    # Run only on the local extension ZIP produced by scripts/package.py.
    dest.mkdir(parents=True, exist_ok=False)
    kit = dest / "kit"
    with zipfile.ZipFile(package) as z:
        assert z.testzip() is None
        z.extractall(kit)
    module = kit / "fit" / "contour.py"
    source = module.read_bytes()
    frozen = read(RESULTS / "method.json")["method"]
    assert signature(source) == frozen["astra_modeler/fit/contour.py"]
    module.write_bytes(control(source.decode()).encode())
    for part in ("eyes", "hair"):
        for n in range(1, 25):
            key = f"{part}{n:02d}"
            shutil.copytree(original / key / "input", dest / key / "input")
    print("Prepared isolated mask control", signature(module.read_bytes()))


def summarize(groups):
    report = summary(groups)
    for entry in report.values():
        entry.pop("gate")
    return report


def save(root, original, folder):
    import numpy as np

    source = read(folder / "paired.json")
    cases = {}
    masks = {}
    for part, group in source["cases"].items():
        cases[part] = []
        for item in group:
            key = item["case"]
            a, b = original / key, root / key
            for label in ("base", "goal"):
                with (
                    np.load(a / (label + ".npz"), allow_pickle=False) as x,
                    np.load(b / (label + ".npz"), allow_pickle=False) as y,
                ):
                    assert set(x.files) == set(y.files)
                    assert all(np.array_equal(x[k], y[k]) for k in x.files)
            shape = read(a / "shape" / "study" / "fit.json")
            blur = read(b / "blur" / "study" / "fit.json")
            for field in (
                "guide",
                "source",
                "part",
                "backend",
                "frames",
                "limits",
                "stability_px",
                "blender",
            ):
                assert shape[field] == blur[field], (field, key)
            for t in shape["targets"]:
                for kind in ("valid", "mask", "model"):
                    file = t["id"] + "." + kind + ".png"
                    assert shape["candidates"][0]["files"][file] == blur["candidates"][0]["files"][file]
            with np.load(b / "blur.npz", allow_pickle=False) as data:
                masks[key] = {name: rows(data[name]) for name in sorted(data.files)}
            cases[part].append(dict(case=key, base=item["base"], prior=measure(b, "blur"), new=item["new"]))
    with (
        (folder / "blur-masks.json.gz").open("xb") as file,
        gzip.GzipFile(filename="", mode="wb", fileobj=file, mtime=0) as dest,
    ):
        dest.write(json.dumps(masks, separators=(",", ":")).encode("ascii"))
    data = dict(
        summary=summarize(cases),
        cases=cases,
        control_sha256=signature((root / "kit/fit/contour.py").read_bytes()),
    )
    output(folder / "ablation.json", data)
    print(json.dumps(data["summary"], indent=2))


def verify(folder=RESULTS):
    data = read(folder / "ablation.json")
    # Verify the actual release used in this study, even after the current solver changes.
    package = Path(__file__).resolve().parents[2] / "dist/astra_modeler-0.8.0.zip"
    with zipfile.ZipFile(package) as archive:
        module = archive.read("fit/contour.py").decode("utf-8")
    assert signature(control(module).encode()) == data["control_sha256"]
    with gzip.open(folder / "blur-masks.json.gz", "rt", encoding="ascii") as f:
        extra = json.load(f)
    with gzip.open(folder / "projections.json.gz", "rt", encoding="ascii") as f:
        records = json.load(f)["primary"]
    assert set(extra) == set(records)
    main = read(folder / "paired.json")["cases"]
    assert set(main) == set(data["cases"])
    total = 0
    for part, items in data["cases"].items():
        for item, primary in zip(items, main[part], strict=True):
            assert all(item[k] == primary[k] for k in ("case", "base", "new"))
            key = item["case"]
            source = records[key]
            entry = dict(masks=[], views={})
            for method in ("goal", "base", "new", "prior"):
                fields = (
                    extra[key]
                    if method == "prior"
                    else {k: source["masks"][i] for k, i in source["views"][method].items()}
                )
                entry["views"][method] = {}
                for name, mask in fields.items():
                    if mask not in entry["masks"]:
                        entry["masks"].append(mask)
                    entry["views"][method][name] = entry["masks"].index(mask)
            total += check_case(entry, item)
    assert summarize(data["cases"]) == data["summary"]
    print("Compared response fields and verified", total, "distances")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder", type=Path, default=RESULTS)
    s = p.add_mutually_exclusive_group()
    s.add_argument("--prepare", nargs=3, type=Path, metavar=("PACKAGE", "PRIMARY", "CONTROL"))
    s.add_argument("--measure", nargs=2, type=Path, metavar=("CONTROL", "PRIMARY"))
    a = p.parse_args()
    if a.prepare:
        prepare(*a.prepare)
    elif a.measure:
        save(*a.measure, a.folder)
    else:
        verify(a.folder)
