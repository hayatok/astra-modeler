# SPDX-License-Identifier: GPL-3.0-or-later
"""Run an isolated Astra Fit CLI and choose an eligible recipe using only the training metrics."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def run(case, cli, mode, label, rounds=1):
    inputs = case / "input"
    out = case / label
    if (out / "selection.json").is_file():
        raise FileExistsError(out)
    out.mkdir()
    part = load(inputs / "guide.json")["part"]
    args = [
        sys.executable,
        "-I",
        str(cli),
        "fit",
        "--recipe",
        str(inputs / "recipe.json"),
        "--project",
        str(inputs / "project.json"),
        "--guide",
        str(inputs / "guide.json"),
        "--backend",
        "opencv",
        "--suggest",
        "--rounds",
        str(rounds),
        "--stability",
        "-o",
        str(out / "study"),
    ]
    if mode == "shape":
        args.append("--shape")
    elif part == "hair":
        args.append("--flow")
    started = time.monotonic()
    with (out / "command.log").open("wb") as f:
        res = subprocess.run(
            args,
            cwd=inputs,
            env={k: v for k, v in os.environ.items() if not k.upper().startswith(("OPENAI_", "ASTRA_"))},
            timeout=900,
            stdout=f,
            stderr=subprocess.STDOUT,
        )
    elapsed = time.monotonic() - started
    if res.returncode:
        raise RuntimeError(
            str(case) + " " + (out / "command.log").read_text(encoding="utf-8", errors="replace")[-600:]
        )
    data = load(out / "study/fit.json")
    assert data["part"] == part and data["backend"]["name"] == "opencv" and data["stability_px"] == 1
    if mode == "shape":
        assert data["solver"] == "shape"
    allowed = [t for t in data["candidates"] if t["eligible"]]
    if allowed:
        choice = max(allowed, key=lambda t: t["comparisons"][0]["mean_gain_units"])
        assert choice["checks"] and set(choice["checks"].values()) == {"pass"}
        assert not choice["reasons"] and not choice["blocked"]
        assert choice["stability"]["passes"] == choice["stability"]["total"]
    else:
        choice = data["candidates"][0]
    best = choice["id"]
    row = load(out / "study" / best / "recipe.json")["character"][0]
    summary = dict(
        row=row,
        report=data["id"],
        selection=best,
        seconds=round(elapsed, 3),
        stop=data["stop"],
        blocked=data["candidates"][0]["blocked"],
        attempts=len(data["candidates"]) - 1,
        reasons={t["id"]: t["reasons"] for t in data["candidates"][1:]},
        pass_count=len(allowed),
        exposure_loss=choice["comparisons"][0]["max_visibility_loss"] if allowed else 0,
    )
    (out / "selection.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(case.name, best, summary["stop"], summary["blocked"], summary["seconds"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("kit", type=Path)
    parser.add_argument("mode", choices=["baseline", "shape"])
    parser.add_argument("--label")
    parser.add_argument("--rounds", type=int, choices=(1, 2, 3), default=1)
    parser.add_argument("--count", type=int, default=24)
    parser.add_argument("--start", type=int, default=1)
    parser.add_argument("--part", choices=["eyes", "hair"], nargs="+", default=["eyes", "hair"])
    a = parser.parse_args()
    root = a.root.resolve(strict=True)
    label = a.label or a.mode
    if not label.isidentifier() or label == "input":
        raise ValueError("Invalid experiment label")
    with tempfile.TemporaryDirectory() as tmp:
        if a.kit.is_file():
            print(a.mode, a.kit.name, hashlib.sha256(a.kit.read_bytes()).hexdigest(), flush=True)
            with zipfile.ZipFile(a.kit) as archive:
                archive.extractall(tmp)
            cli = next(Path(tmp).rglob("agent.py"))
        else:
            cli = a.kit.resolve() / "agent.py"
        for i in range(a.start, a.count + 1):
            for part in a.part:
                run(root / (part + f"{i:02}"), cli, a.mode, label, a.rounds)
