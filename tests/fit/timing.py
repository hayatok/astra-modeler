# SPDX-License-Identifier: GPL-3.0-or-later
"""Wall time from the CLI through the final report. Run in a quiet environment."""

import json
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ADDON = ROOT / "astra_modeler"


def run(tmp, kind, i):
    out = tmp / str(i)
    args = [
        sys.executable,
        str(ADDON / "agent.py"),
        "fit",
        "--recipe",
        str(ROOT / "examples/inputs/character/courier.json"),
        "--project",
        str(ROOT / "examples/inputs/character/project.json"),
        "--guide",
        str(ROOT / "examples/inputs/fit/hair.json"),
        "--backend",
        kind,
        "-o",
        str(out),
    ]
    start = time.perf_counter()
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL)
    elapsed = time.perf_counter() - start
    data = json.loads((out / "fit.json").read_text(encoding="utf-8"))
    base = data["candidates"][0]
    return dict(
        backend=data["backend"],
        blender=data["blender"],
        seconds=round(elapsed, 4),
        id=data["id"],
        hashes={k: v for k, v in base["files"].items() if k.endswith((".mask.png", ".model.png"))},
        distances={key: info["contour_px"] for key, info in base["targets"].items()},
    )


with tempfile.TemporaryDirectory(prefix="astra-timing-") as temp:
    first = ["builtin", "opencv"]
    order = first + first[::-1] + first[::-1] + first + first
    series = [run(Path(temp), kind, i) for i, kind in enumerate(order)]
    assert all(s["hashes"] == series[0]["hashes"] for s in series)
    assert all(
        abs(value - series[0]["distances"][key]) < 0.0001
        for s in series
        for key, value in s["distances"].items()
    )
    times = {kind: [s["seconds"] for s in series if s["backend"]["name"] == kind] for kind in first}
    result = dict(
        scene="courier",
        guide="hair",
        mode="measure",
        seconds={k: dict(median=statistics.median(v), low=min(v), high=max(v)) for k, v in times.items()},
        samples=series,
    )
    print(json.dumps(result, indent=2))
