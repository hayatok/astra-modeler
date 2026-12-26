# SPDX-License-Identifier: GPL-3.0-or-later
"""Review the agent-curated combination separately from any automatic selection."""

import argparse
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from astra_modeler.spec import fingerprint
from astra_modeler.studio import judge
from astra_modeler.studio.records import Study


def combine(source, proposal):
    views = ["front", "left", "right", "full", "profile", "high_r"]
    if (source.size, source.meta["samples"], source.meta["blender"]) != (
        proposal.size,
        proposal.meta["samples"],
        proposal.meta["blender"],
    ):
        raise ValueError("Settings differ")
    for view in views:
        if (
            source.items["base"]["frames"][view]["camera"]
            != proposal.items["base"]["frames"][view]["camera"]
        ):
            raise ValueError("Camera differs")
    for key in ["outfit", "palette", "rotate", "scale", "origin", "quality", "part", "style"]:
        if source.rows["base"].get(key) != proposal.rows["base"].get(key):
            raise ValueError("Unexpected design change")
    return SimpleNamespace(
        id=fingerprint([source.id, proposal.id]),
        part="finish",
        views=views,
        items={"base": source.items["base"], "combined": proposal.items["base"]},
        checks={"base": source.checks["base"], "combined": proposal.checks["base"]},
        image=lambda k, v: (source if k == "base" else proposal).image("base", v),
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("source", type=Path)
    p.add_argument("proposal", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--live", action="store_true")
    p.add_argument("--env-file", type=Path)
    args = p.parse_args()
    match = combine(Study(args.source), Study(args.proposal))
    print(
        judge.evaluate(
            match,
            args.out,
            views=match.views,
            live=args.live,
            env_file=args.env_file,
            max_calls=4,
            originals=judge.references([ROOT / "astra_modeler/demo/character/reference.png"]),
        )
    )


if __name__ == "__main__":
    main()
