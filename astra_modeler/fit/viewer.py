# SPDX-License-Identifier: GPL-3.0-or-later
"""A self-contained report. No HTTP requests, server or local file access from the page."""

import base64
import json
from pathlib import Path


def image(path):
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def write(folder, report, roots=None):
    roots = roots or [folder / item["id"] for item in report["candidates"]]
    data = dict(report=report, targets=[], candidates=[])
    data["crops"] = {ref: image(roots[0] / (ref + ".crop.png")) for ref in report["frames"]}
    for t in report["targets"]:
        data["targets"].append(
            {k: image(roots[0] / (t["id"] + "." + k + ".png")) for k in ("ref", "mask", "valid")}
        )
    for root in roots:
        data["candidates"].append(
            dict(
                pieces=json.loads((root / "pieces.json").read_text(encoding="utf-8")),
                previews={ref: image(root / (ref + ".preview.png")) for ref in report["frames"]},
                ids={ref: image(root / (ref + ".ids.png")) for ref in report["frames"]},
                models=[image(root / (t["id"] + ".model.png")) for t in report["targets"]],
            )
        )
    page(folder, "viewer", data)


def page(folder, name, data):
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace(
        "<", r"\u003c"
    )
    template = Path(__file__).with_name(name + ".html").read_text(encoding="utf-8")
    (folder / "index.html").write_text(template.replace("/*DATA*/", payload), encoding="utf-8")
