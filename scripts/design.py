# SPDX-License-Identifier: GPL-3.0-or-later
"""Assemble the offline Japanese drawing guide from standard blank Turnaround output."""

import base64
import hashlib
import io
import json
import zipfile

from package import ROOT, SOURCE, VERSION

PAPER = ROOT / "docs/v9/paper"
DIRECTIONS = (("front", 0), ("p045", 45), ("p090", 90), ("m045", -45), ("m090", -90), ("back", 180))


def encode(raw):
    return base64.b64encode(raw).decode("ascii")


def validate(info, region, paper, frame):
    content = info.copy()
    key = content.pop("id")
    expected = json.dumps(content, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()
    if key != hashlib.sha256(expected).hexdigest():
        raise ValueError("Unrecognized angle metadata")
    if (
        info["format"] != "astra-turnaround-1"
        or any(info[k] is not None for k in ("source", "stage", "collection", "frame"))
        or info["region"] != region
        or (info["size"], info["rows"], info["columns"]) != (1024, 2, 3)
        or info["files"] != {"layout.png": hashlib.sha256(paper).hexdigest()}
        or tuple((f["id"], f["yaw"]) for f in info["frames"]) != DIRECTIONS
        or any(f["pitch"] or f["sha256"] != hashlib.sha256(frame).hexdigest() for f in info["frames"])
    ):
        raise ValueError("Expected a blank six-view drawing sheet")


def materials(region):
    folder = PAPER / region
    raw = {
        name: (folder / name).read_bytes()
        for name in ("layout.png", "turnaround.json", "prompt.txt", "prompt-ja.txt")
    }
    info = json.loads(raw["turnaround.json"])
    frame = (folder / "front.png").read_bytes()
    paper = raw["layout.png"]
    validate(info, region, paper, frame)
    # Each empty square has the same guide lines. Keep a single source copy.
    page = (SOURCE / "fit/turn.html").read_text(encoding="utf-8")
    if page.count("/*DATA*/") != 1:
        raise ValueError("Turnaround viewer template changed")
    data = dict(
        info=info,
        prompt=raw["prompt.txt"].decode("utf-8"),
        prompt_ja=raw["prompt-ja.txt"].decode("utf-8"),
        grid="data:image/png;base64," + encode(paper),
        lines=None,
        images=["data:image/png;base64," + encode(frame)] * len(DIRECTIONS),
    )
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    raw["index.html"] = page.replace("/*DATA*/", payload.replace("<", r"\u003c")).encode()
    raw.update({name + ".png": frame for name, _ in DIRECTIONS})
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as dest:
        for name, content in sorted(raw.items()):
            member = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            member.create_system = 3
            member.external_attr = 0o100644 << 16
            dest.writestr(member, content, compress_type=zipfile.ZIP_DEFLATED)
    return dict(paper=encode(paper), full=encode(output.getvalue()), review=encode(raw["index.html"]))


def build():
    assets = {name: materials(name) for name in ("head", "whole")}
    js = (PAPER / "design.js").read_text(encoding="utf-8")
    template = (PAPER / "design.html.in").read_text(encoding="utf-8")
    if VERSION not in template or js.count("__ASSETS__") != 1:
        raise ValueError("Update the drawing guide before release")
    js = js.replace("__ASSETS__", json.dumps(assets, separators=(",", ":")))
    digest = encode(hashlib.sha256(js.encode()).digest())
    return template.replace("__SCRIPT__", digest).replace("__PROGRAM__", js).encode()
