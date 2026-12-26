# SPDX-License-Identifier: GPL-3.0-or-later
"""Sequential reversible proposals. The model never supplies code, edits or file names."""

import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

from ..spec import fingerprint, integer, number, read
from . import judge, options, preference, rubric, transport
from .records import Study, write

AGENT = Path(__file__).resolve().parents[1] / "agent.py"


def invoke(arguments):
    """The child loads bpy, never the API key or user callbacks."""
    child = [sys.executable, str(AGENT), *map(str, arguments)]
    result = subprocess.run(
        child,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        encoding="utf-8",
        errors="replace",
        env={k: v for k, v in os.environ.items() if not k.upper().startswith("OPENAI_")},
    )
    if result.returncode:
        lines = [
            s
            for s in result.stderr.splitlines()
            if s.startswith(("ValueError:", "RuntimeError:", "Astra:", "Blender not found"))
        ]
        raise RuntimeError(lines[-1] if lines else "Blender operation failed: " + str(arguments[0]))
    return json.loads(result.stdout)


def check_views(part):
    return list(rubric.GUARDS.get(part, ("front", "left", "right", "full"))) + (
        ["side", "rear_l"] if part in rubric.GUARDS else ["high_r", "low_l"]
    )


def schedule(args, row, history):
    if not args.parts or len(set(args.parts)) != len(args.parts):
        raise ValueError("Use each part once per round")
    number(args.strength, 0.1, 1.5, "strength")
    integer(args.rounds, 1, 4, "rounds")
    integer(args.size, 128, 1536, "size")
    integer(args.samples, 1, 128, "samples")
    integer(args.max_calls, 1, 256, "max calls")
    number(args.threshold, 0.5, 0.99, "confidence threshold")
    steps = []
    for r in range(args.rounds):
        for part in args.parts:
            if row.get("part", "head") != "figure" and part in ("costume", "body"):
                raise ValueError("The body and costume presets need a full figure")
            first = not steps and args.first_plan
            pref = preference.preference(history, part)["direction"]
            control = (
                args.direction if args.direction != "auto" else {0: "both", 1: "plus", -1: "minus"}[pref]
            )
            strength = max(0.05, round(args.strength * 0.60**r, 5))
            if first:
                candidates = options.choices(row, part, read(first))[1:]
                control = "plan"
                n = len(candidates)
            else:
                n = 2 if control == "both" else 1
            # Reserve the extra pair of calls per scope for comparison with the immutable original.
            reserve = check_views(part)
            primary = [s for s in options.default_views(row, part) if s not in reserve[-2:]]
            steps.append(
                dict(
                    round=r + 1,
                    part=part,
                    direction=control,
                    strength=strength,
                    primary=primary,
                    guard=reserve,
                    max_calls=4 * (n + 1),
                )
            )
    return steps


def anchor_pair(anchor, candidate, key, views):
    """A final comparison includes two angles not shown to the selector."""
    if anchor.size != candidate.size or anchor.meta["samples"] != candidate.meta["samples"]:
        raise ValueError("Incompatible render settings")
    for shot in views:
        if anchor.items["base"]["frames"][shot]["camera"] != candidate.items[key]["frames"][shot]["camera"]:
            raise ValueError("Anchor would use a different camera")
    return SimpleNamespace(
        id=fingerprint(dict(anchor=anchor.id, study=candidate.id, key=key, views=views)),
        part=candidate.part,
        views=views,
        items={"base": anchor.items["base"], key: candidate.items[key]},
        checks={"base": anchor.checks["base"], key: candidate.checks[key]},
        image=lambda k, s: (anchor if k == "base" else candidate).image(k, s),
    )


def decide(results):
    accepted = [k for k, r in results.items() if r.get("adopt") is True and not r["blocked"]]
    if not accepted:
        return None

    # Compare gains against each pair's own copy of the baseline, not the absolute score.
    def rank(k):
        scores = results[k]["scores"]
        return tuple(
            round(scores[axis][k] - scores[axis]["base"], 4) for axis in ("charm", "likeness", "finish")
        )

    top = sorted(accepted, key=rank, reverse=True)
    if len(top) > 1 and rank(top[0]) == rank(top[1]):
        return None
    return top[0]


def cleared(result, key):
    v = result["results"].get(key)
    if not v:
        return False
    # A tie on the initial anchor can preserve a previous win. An ambiguous vote never can.
    return v["adopt"] or (v["votes"]["appeal"] == "tie" and v["blocked"] == ["no_stable_appeal_win"])


def run(args):
    start = options.single(read(args.recipe))
    events = preference.read_profile(args.profile)
    steps = schedule(args, start, events)
    originals = judge.references(args.reference)
    if args.live and not originals:
        raise ValueError("Automatic selection requires an original PNG via --reference")
    ceiling = sum(step["max_calls"] for step in steps)
    if args.live and ceiling > args.max_calls:
        raise ValueError(
            f"Reserve {ceiling} calls for this plan including anchor checks, or use fewer steps"
        )
    out = args.output
    if out.exists() or out.is_symlink():
        raise ValueError("Use a new output folder")
    if args.save:
        s = args.save.resolve()
        if (
            s.suffix.lower() != ".blend"
            or args.save.is_symlink()
            or s.exists()
            or s == out.resolve()
            or out.resolve() in s.parents
            or s in out.resolve().parents
        ):
            raise ValueError("Use a new .blend file outside the output folder")
    client = transport.Client(args.max_calls, args.env_file) if args.live else None
    out.mkdir(parents=True, exist_ok=False)
    write(
        out / "schedule.json",
        dict(
            steps=steps,
            live=args.live,
            max_calls=ceiling if args.live else 0,
            originals=[transport.descriptor(r) for r in originals],
        ),
    )
    previous = start
    source = args.recipe
    anchor = None
    history = []
    receipts = []
    champions = {}
    for i, step in enumerate(steps):
        part = step["part"]
        dest = out / f"{i + 1:02d}-{part}"
        dest.mkdir()
        views = list(
            dict.fromkeys(
                step["primary"] + step["guard"] + ([v for t in steps for v in t["guard"]] if i == 0 else [])
            )
        )
        cmd = [
            "studio",
            "--recipe",
            source,
            "--part",
            part,
            "--views",
            *views,
            "--size",
            args.size,
            "--samples",
            args.samples,
            "-o",
            dest / "study",
        ]
        if step["direction"] == "plan":
            cmd += ["--plan", args.first_plan]
        else:
            cmd += ["--strength", step["strength"], "--direction", step["direction"]]
        invoke(cmd)
        study = Study(dest / "study")
        if study.meta["source"] != fingerprint(previous) or study.views != views or study.part != part:
            raise ValueError("Input changed during evaluation")
        if not study.items["base"]["passed"]:
            raise ValueError("Baseline failed geometry. Review " + str(dest / "study" / "next.md"))
        if anchor is None:
            anchor = study
            preference.snapshot(out / "initial", study, "base")
        options_api = dict(
            originals=originals,
            live=args.live,
            max_calls=args.max_calls,
            client=client,
            threshold=args.threshold,
        )
        review = judge.evaluate(study, dest / "review", views=step["primary"], **options_api)
        if args.live:
            receipts.append(review)
        selected = decide(review.get("results", {}))
        action = "keep" if args.live else "manual_review"
        if selected:
            against = anchor_pair(anchor, study, selected, step["guard"])
            guard = judge.evaluate(against, dest / "guard", views=step["guard"], **options_api)
            receipts.append(guard)
            if cleared(guard, selected):
                action = "accept"
            else:
                action = "rollback"
        key = selected if action == "accept" else "base"
        if action == "accept":
            champions[part] = dict(step=i + 1, candidate=key, recipe_id=study.items[key]["recipe_id"])
        preference.snapshot(dest / "retained", study, key)
        previous = study.rows[key]
        source = dest / "retained" / "recipe.json"
        event = dict(
            part=part,
            step=i + 1,
            study=study.id,
            selection=selected,
            action=action,
            retained=key,
            recipe_id=study.items[key]["recipe_id"],
            report=dest.name + "/study/index.html",
        )
        write(dest / "decision.json", event)
        history.append(event)
    preference.snapshot(out / "best", study, key)
    total = transport.usage(receipts)
    total["calls"] = sum(r["usage"]["calls"] for r in receipts)
    if client and total["calls"] != client.calls:
        raise RuntimeError("Incomplete API usage record")
    result = dict(
        format="astra-refine-1",
        live=args.live,
        usage=total,
        steps=history,
        champions=champions,
        recipe=str(out / "best" / "recipe.json"),
        project=str(out / "best" / "project.json"),
        initial=fingerprint(start),
        final=fingerprint(previous),
    )
    write(out / "timeline.json", result)
    if args.save:
        saved = invoke(
            [
                "build",
                "--recipe",
                result["recipe"],
                "--project",
                result["project"],
                "--require-pass",
                "--save",
                args.save,
                "-o",
                out / "build",
            ]
        )
        result["saved"] = saved["saved"]
    return result
