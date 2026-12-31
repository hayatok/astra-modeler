# SPDX-License-Identifier: GPL-3.0-or-later
"""Workflow CLI implementations shared between Blender's isolated worker and normal Python."""

from ...spec import read
from .. import edits
from . import journal
from .methods import cards_for
from .plan import EDIT_SECTIONS, STAGES, STUDIES, settings


def run(args, context=None):
    if args.action == "list":
        if args.step and args.step not in STAGES:
            raise ValueError("Unknown stage. Choose from " + ", ".join(STAGES))
        if args.step:
            return dict(step=args.step, **STAGES[args.step], methods=cards_for(args.step))
        return dict(stages={k: v["title"] for k, v in STAGES.items()}, studies=STUDIES)
    if args.action == "start":
        return journal.start(
            args.folder,
            goal=args.goal,
            keep=args.keep,
            focus=args.focus,
            holdout=args.holdout,
            reference=args.reference,
            plan=args.plan,
            cards=args.card,
        )
    if args.action == "status":
        return journal.status(args.folder, history=args.history, html=args.html)
    if args.action == "add":
        return journal.add(args.folder, args.card, revision=args.revision)
    if args.action == "record":
        return journal.record(
            args.folder,
            step=args.step,
            choice=args.choice,
            note=args.note,
            evidence=args.evidence,
            review=args.review,
            change=args.change,
            actor=args.actor,
            revision=args.revision,
            method=args.method,
            seen=args.seen,
            select=args.select,
        )
    if args.action == "locate":
        record, image = journal.for_pixel(args.folder, args.blend, args.image, args.at)
        if context is None:
            return None
        from .inspection import locate

        return locate(context, record, image, args.at)
    if args.action == "inspect":
        inputs = dict(test=args.test, views=args.views, poses=args.poses, lock=args.lock, piece=args.piece)
        if context is None:
            if not args.blend.is_file() or args.blend.suffix.lower() != ".blend":
                raise ValueError("Choose a local .blend scene")
            state = journal.active(args.folder, args.step, args.revision)
            if args.repeat is not None:
                if any(v is not None for v in (*inputs.values(), args.height, args.samples, args.method)):
                    raise ValueError("--repeat uses the original views, pose, size, lock and settings")
                journal.baseline(state, args.repeat)
            else:
                if args.method:
                    inputs["test"] = journal.technique(state, args.method)["study"]
                settings(state["plan"], args.step, **inputs)
            if args.edits is not None:
                if args.repeat is None or args.step not in EDIT_SECTIONS:
                    raise ValueError(
                        "Use --edits with --repeat on the face, body, hair, clothing or rig step"
                    )
                edits.scoped(read(args.edits), EDIT_SECTIONS[args.step])
            return None
        from .inspection import inspect

        return inspect(
            context,
            args.folder,
            step=args.step,
            revision=args.revision,
            source=args.blend,
            height=args.height,
            samples=args.samples,
            method=args.method,
            repeat=args.repeat,
            edits=args.edits,
            **inputs,
        )
    raise ValueError("Unsupported workflow action")
