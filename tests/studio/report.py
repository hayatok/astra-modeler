# SPDX-License-Identifier: GPL-3.0-or-later
"""Pack evidence from the fixed Lyra studies. The optional report builder uses ImageMagick."""

import argparse
import base64
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]
from order_trial import studies

from astra_modeler.spec import digest, fingerprint, read
from astra_modeler.studio import preference
from astra_modeler.studio.records import Study


def save(path, data):
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )


def evidence(folder):
    record = read(folder / "evaluation.json")
    if record["id"] != fingerprint({k: v for k, v in record.items() if k != "id"}):
        raise ValueError("Invalid evaluation")
    calls = [read(p) for p in sorted(folder.glob("call-*.json"))]
    if record["call_fingerprints"] != [fingerprint(c) for c in calls] or record["usage"]["calls"] != len(
        calls
    ):
        raise ValueError("Incomplete evidence")
    return record, calls


def main():
    p = argparse.ArgumentParser()
    p.add_argument("work", type=Path)
    args = p.parse_args()
    work = args.work
    result = ROOT / "results/v6"
    result.mkdir(parents=True, exist_ok=True)
    report = {"images": {}, "pairs": [], "model": "gpt-6-luna"}
    records = {}
    calls = {}

    def image(path, width=448):
        key = digest(path)[:16]
        if key not in report["images"]:
            webp = subprocess.check_output(
                ["convert", str(path), "-strip", "-resize", f"{width}x{width}>", "-quality", "94", "webp:-"]
            )
            report["images"][key] = "data:image/webp;base64," + base64.b64encode(webp).decode("ascii")
        return key

    for label, path in studies(work):
        s = Study(path)
        a, c1 = evidence(work / ("judged-" + label))
        b, c2 = evidence(work / "order" / label)
        if (
            a["study"] != s.id
            or b["study"] != s.id
            or a["views"] != b["views"]
            or a["results"].keys() != b["results"].keys()
        ):
            raise ValueError("Different trial inputs")
        records[label] = dict(standard=a, adjacent=b)
        calls[label] = dict(standard=c1, adjacent=c2)
        for key, record in a["results"].items():
            pair = dict(
                pair=preference.pair_id(s, key),
                study=s.id,
                part=s.part,
                direction=s.items[key]["direction"],
                api=record["votes"]["appeal"],
                views={},
            )
            for view in a["views"]:
                pair["views"][view] = [image(path / k / (view + ".png")) for k in ("base", key)]
            report["pairs"].append(pair)
    tests = []
    for name in ("hair", "eyes", "face"):
        a, c = evidence(work / ("judged-crop-" + name))
        records["region-" + name] = a
        calls["region-" + name] = c
    for directory in sorted((work / "loop").glob("*/*/evaluation.json")):
        a, c = evidence(directory.parent)
        tag = directory.parent.parent.name + "-" + directory.parent.name
        records[tag] = a
        calls[tag] = c
        tests.extend(c)
    final, c = evidence(work / "combined")
    records["combined"] = final
    calls["combined"] = c
    calls["pilot"] = read(work / "probe-decision.json")
    total = Counter()
    # Count the verified trial responses only. Additional work under the same parent is unrelated.
    ledger = [calls["pilot"]]
    for name, group in calls.items():
        if name == "pilot":
            continue
        if isinstance(group, list):
            ledger.extend(group)
        else:
            ledger.extend(group["standard"])
            ledger.extend(group["adjacent"])
    for receipt in ledger:
        total.update(receipt["usage"])
        total["calls"] += 1
    records["usage"] = dict(total)
    timeline = read(work / "loop" / "timeline.json")
    # Reconstruct from persisted receipts. Early development builds counted review stages as requests.
    timeline["usage"]["calls"] = len(tests)
    if timeline["usage"]["input_tokens"] != sum(c["usage"]["input_tokens"] for c in tests):
        raise ValueError("Unexpected token receipt")
    for field in ("project", "recipe"):
        timeline.pop(field)
    records["loop"] = timeline
    save(result / "evaluations.json", records)
    save(result / "answers.json", calls)
    report["usage"] = dict(total)
    report["combined"] = final["results"]["combined"]
    report["original"] = image(ROOT / "astra_modeler/demo/character/reference.png", 1110)

    primary = ("front", "left", "right", "profile", "full", "high_r", "low_l", "bare_r")
    report["before"] = {s: image(work / "hair/base" / (s + ".png")) for s in primary}
    report["after"] = {s: image(work / "art/base" / (s + ".png")) for s in primary}
    report["expressions"] = {
        p.name.split("-")[0]: image(p) for p in sorted((work / "reopened-stage").glob("*-front.png"))
    }
    visibility = []
    for folder in ("hair/base", "hair/plus", "hair/minus", "art/base"):
        data = read(work / folder / "inspection.json")
        save(result / (folder.replace("/", "-") + ".json"), data)
        if folder != "hair/minus":
            visibility.append({(i["yaw"], i["side"]): i["ratio"] for i in data["visibility"]})
    report["visibility"] = [
        [a, s, *[d[a, s] for d in visibility]]
        for a, s in [(-45, "L"), (0, "L"), (0, "R"), (45, "R"), (60, "R")]
    ]
    check = read(work / "reopened-stage" / "verification.json")
    if check["status"] != "pass" or check["file"] != digest(work / "Lyra-Studio.blend"):
        raise ValueError("Recheck the exported file")
    save(result / "verification.json", check)
    motion = read(work / "motion-check/verification.json")
    if motion["status"] != "pass" or motion["file"] != digest(work / "Lyra-Motion.blend"):
        raise ValueError("Recheck the saved motion")
    save(result / "motion.json", motion)
    save(result / "reference.json", read(work / "refcheck/consistency.json"))
    folder = work / "audit-release"
    audit = read(folder / "verification.json")
    if audit["status"] != "pass" or audit["file"] != check["file"]:
        raise ValueError("Audit must use the same reopened file")
    save(result / "audit.json", audit)
    save(result / "angles.json", read(folder / "inspection.json")["visibility"])
    tilted = Study(work / "elevated")
    if tilted.rows["base"] != read(ROOT / "astra_modeler/demo/studio/lyra.json")["character"][0]:
        raise ValueError("Unexpected base for the supplemental experiment")
    report["hairStudy"] = {}
    for k in ("base", "lift", "short"):
        if not tilted.items[k]["passed"]:
            raise ValueError("Inspect the hair candidates")
        stats = tilted.checks[k]
        selected = read(tilted.folder / k / "recipe.json")
        save(result / ("high-" + k + ".json"), stats)
        if k != "base":
            save(result / ("Lyra-" + k + ".json"), selected)
        by_view = {}
        positions = {
            "left": (-45, 0),
            "right": (45, 0),
            "upper_l": (-45, 35),
            "upper_r": (45, 35),
            "steep_l": (-45, 45),
            "steep_r": (45, 45),
        }
        for name in tilted.views:
            ratio = None
            if name in positions:
                yaw, pitch = positions[name]
                ratio = next(
                    v["ratio"]
                    for v in stats["visibility"]
                    if v["yaw"] == yaw
                    and v.get("pitch", 0) == pitch
                    and v["side"] == ("L" if yaw < 0 else "R")
                )
            by_view[name] = dict(key=image(tilted.folder / k / (name + ".png")), ratio=ratio)
        report["hairStudy"][k] = dict(views=by_view, recipe=selected)
    save(result / "elevated.json", tilted.meta)
    report["inspection"] = {}
    for group, shots in audit["audit"].items():
        views = report["inspection"][group] = []
        for item in shots.values():
            file = folder / item["image"]
            if digest(file) != item["sha256"]:
                raise ValueError("Changed inspection image")
            views.append(dict(key=image(file), title=item["title"], iris=item.get("iris", {})))
    report["inspection"]["motion"] = [
        dict(key=image(work / "motion-check" / s["image"]), title=f"{frame} フレーム目", iris={})
        for frame, s in motion["frames"].items()
    ]
    if [len(report["inspection"][g]) for g in ("face", "turn", "details", "blink", "motion")] != [
        18,
        16,
        10,
        4,
        5,
    ]:
        raise ValueError("Incomplete stage audit")
    trials = [r for r in records.values() if "standard" in r]
    counts = {}
    for mode in ["standard", "adjacent"]:
        results = [j for r in trials for j in r[mode]["results"].values()]
        counts[mode] = dict(
            n=len(results),
            adopted=sum(v["adopt"] for v in results),
            votes={axis: dict(Counter(v["votes"][axis] for v in results)) for axis in results[0]["votes"]},
        )
    report["counts"] = counts
    if len(report["pairs"]) != 22 or len(set(p["pair"] for p in report["pairs"])) != 22:
        raise ValueError("Wrong study count")
    save(result / "counts.json", counts)
    template = (ROOT / "docs/v6/review.html").read_text(encoding="utf-8")
    page = template.replace(
        "/*ASTRA_DATA*/",
        json.dumps(report, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c"),
    )
    dest = ROOT / "dist/Astra-0.6.0-Review-ja.html"
    dest.write_text(page, encoding="utf-8")
    print("Report", dest.stat().st_size, "bytes", len(report["images"]), "images", dict(total))


if __name__ == "__main__":
    main()
