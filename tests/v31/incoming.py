# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay image handoff from saved responses without generating any images."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CASES = (
    ("face", "normal", ["face"], "顔の拡大図。目と口は手で対応付け、髪の外形は使わない。"),
    (
        "normal_sheet",
        "normal_sheet",
        ["front", "side"],
        "3区画の向きを確認。指、重なる輪郭、細いひだの法線には不確実さがある。",
    ),
    (
        "turnaround",
        "turnaround",
        ["front", "side"],
        "正面、画面左向きの側面、背面。腕と毛束が原画と完全には一致しない。",
    ),
    (
        "skirt",
        "normal_sheet",
        ["front", "side"],
        "服の構造の参考。バックルとポーチ、下端の縁飾りは対象外。腰の幅と丈は原画で再確認。",
    ),
)


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def run(agent, dest):
    dest.mkdir(parents=True, exist_ok=False)
    original = ROOT / "examples/v3/project.json"
    source = original

    def call(f, op, *args):
        target = dest / f
        command = [sys.executable, str(agent), "reference", op, *map(str, args), "-o", str(target)]
        res = subprocess.run(command, stdout=subprocess.PIPE, encoding="utf8", check=True)
        return json.loads(res.stdout)

    ids = []
    for number, (label, kind, refs, note) in enumerate(CASES):
        opts = ["--part", label] if label in {"face", "skirt"} else []
        q = call(
            label + "-queue", "blueprint", "--project", original, "--kind", kind, "--ids", *refs, *opts
        )
        item = q["reference_requests"][0]
        print("QUEUE", item["id"], label, flush=True)
        ids.append(item["id"])
        path = ROOT / "examples/v31/drawings" / (label + ".png")
        assigned = call(
            label + "-pending",
            "add",
            path,
            "--id",
            "aux-" + label,
            "--project",
            source,
            "--queue",
            q["queue"],
            "--request",
            item["id"],
        )
        pending = Path(assigned["project"])
        current = read(pending)["references"][-1]
        assert current["status"] == "pending" and current["kind"] == kind
        name = "library" if number == len(CASES) - 1 else label + "-accepted"
        decided = call(name, "accept", current["id"], "--project", pending, "--notes", note)
        source = Path(decided["project"])
        reply = read(source)["references"][-1]
        assert reply["status"] == "accepted" and reply["purpose"] == "structure"
        assert reply["request"] == item["id"] and not reply["camera_confirmed"]
        print("REVIEWED AS SUPPORT", current["id"], reply["sha256"], flush=True)
    assert [q["id"] for q in read(source)["requests"]] == ids
    print("HANDOFF OK", source, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("dest", type=Path)
    p.add_argument("--agent", type=Path, default=ROOT / "astra_modeler/agent.py")
    a = p.parse_args()
    run(a.agent.resolve(), a.dest.resolve())
