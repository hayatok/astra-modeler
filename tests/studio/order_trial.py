# SPDX-License-Identifier: GPL-3.0-or-later
"""Sensitivity to presentation. Preserve exact question wording, image bytes, scopes and thresholds."""

import argparse
import json
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from astra_modeler.studio import judge, rubric, transport
from astra_modeler.studio.records import Study, write


def alternate(study, order, views, references):
    body, qs = original(study, order, views, references)
    req = json.loads(body)
    parts = req["input"][0]["content"]
    offset = 1 + 2 * len(references)
    sorted_parts = parts[:offset]
    for i in range(len(views)):
        for j in (0, 1):
            start = offset + (i + j * len(views)) * 2
            sorted_parts.extend(parts[start : start + 2])
    return transport.payload(sorted_parts, qs), qs


original = rubric.request


def studies(folder):
    for part in ("eyes", "hair", "face", "body", "costume", "detail", "finish"):
        yield part, folder / part
    for part in ("eyes", "face", "finish"):
        yield "large-" + part, folder / "controls-fixed" / part / "study"


def run():
    p = argparse.ArgumentParser()
    p.add_argument("work", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--live", action="store_true")
    p.add_argument("--max-calls", type=int, default=0)
    p.add_argument("--env-file", type=Path)
    args = p.parse_args()
    studies_ = {k: Study(v) for k, v in studies(args.work)}
    refs = judge.references([ROOT / "astra_modeler/demo/character/reference.png"])
    count = sum(len(judge.review_plan(s, refs, judge.chosen_views(s))["tasks"]) for s in studies_.values())
    if args.live and count > args.max_calls:
        raise ValueError(f"Would use {count} API calls")
    if args.out.exists():
        raise ValueError("Use a new output folder")
    client = transport.Client(args.max_calls, args.env_file) if args.live else None
    with (
        patch.object(rubric, "request", alternate),
        patch.object(rubric, "RUBRIC", "astra-order-experiment-1"),
    ):
        for name, s in studies_.items():
            result = judge.evaluate(
                s, args.out / name, originals=refs, live=args.live, max_calls=max(count, 1), client=client
            )
            print(name, result["planned_calls"], flush=True)
    write(args.out / "count.json", dict(planned=count, sent=client.calls if client else 0))


if __name__ == "__main__":
    run()
