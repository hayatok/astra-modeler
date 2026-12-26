# SPDX-License-Identifier: GPL-3.0-or-later
"""Explicit local ballots. Keep human feedback separate from generated judgments."""

from ..spec import boolean_flags, fingerprint, keys, read
from . import options
from .records import Study, write

LABELS = ("original", "alternative", "tie", "uncertain")
SCHEMA = "astra-preferences-1"


def pair_id(study, key):
    def design(row):
        return fingerprint(
            {k: v for k, v in row.items() if k not in {"name", "quality", "origin", "scale", "rotate"}}
        )

    return fingerprint(sorted(design(study.rows[k]) for k in ("base", key)))


def vote(study, ballot):
    fields = ("format", "study", "a", "b", "choice")
    keys(ballot, fields, fields, "ballot")
    if ballot["format"] != "astra-ballot-1" or ballot["study"] != study.id:
        raise ValueError("Ballot is from a different comparison")
    pair = [ballot["a"], ballot["b"]]
    if pair.count("base") != 1 or not set(pair) <= set(study.items):
        raise ValueError("Expected base and one candidate")
    opt = next(k for k in pair if k != "base")
    choice = ballot["choice"]
    if choice in ("A", "B"):
        choice = "original" if pair["AB".index(choice)] == "base" else "alternative"
    elif choice not in ("tie", "uncertain"):
        raise ValueError("Use the downloaded ballot as-is")
    return opt, choice


def read_profile(path):
    if not path:
        return []
    doc = read(path)
    if doc["format"] != SCHEMA or doc["id"] != fingerprint(doc["events"]):
        raise ValueError("Invalid preference history")
    events = doc["events"]
    if not isinstance(events, list) or len(events) > 10000:
        raise ValueError("Unexpected history size")
    seen = set()
    fields = ("pair", "study", "part", "direction", "human", "api", "holdout")
    for row in events:
        keys(row, fields, fields, "feedback record")
        boolean_flags(row, "holdout")
        if (
            row["human"] not in LABELS
            or row["part"] not in options.PARTS
            or row["api"] not in (*LABELS, None, "order_sensitive", "refused")
            or type(row["direction"]) is not int
            or row["direction"] not in (-1, 0, 1)
            or row["pair"] in seen
            or any(
                not isinstance(row[k], str)
                or len(row[k]) != 64
                or any(c not in "0123456789abcdef" for c in row[k])
                for k in ["pair", "study"]
            )
        ):
            raise ValueError("Invalid or repeated feedback")
        seen.add(row["pair"])
    return events


def preference(events, part):
    # Laplace smoothing only ranks which preset is worth showing first. Never changes a vote.
    data = [r for r in events if not r["holdout"] and r["part"] == part and r["human"] != "uncertain"]
    stats = {}
    for d in (1, -1):
        outcomes = [r["human"] for r in data if r["direction"] == d]
        wins = outcomes.count("alternative")
        loss = outcomes.count("original")
        score = (1 + wins) / (2 + len(outcomes))
        stats[str(d)] = dict(wins=wins, losses=loss, ties=outcomes.count("tie"), support=round(score, 4))
    ranked = sorted(stats, key=lambda s: stats[s]["support"], reverse=True)
    lead = stats[ranked[0]]
    strong = (
        lead["wins"] >= 2
        and lead["support"] >= 0.65
        and lead["support"] - stats[ranked[1]]["support"] >= 0.1
    )
    return dict(direction=int(ranked[0]) if strong else 0, directions=stats)


def calibration(events):
    held = [r for r in events if r["holdout"] and r["human"] != "uncertain"]
    labeled = [r for r in held if r["api"] is not None]
    stable = [r for r in labeled if r["api"] in ("original", "alternative", "tie")]
    decisive = [r for r in stable if "tie" not in (r["api"], r["human"])]

    def agreement(rows):
        return dict(
            n=len(rows),
            correct=sum(r["human"] == r["api"] for r in rows),
            fraction=round(sum(r["human"] == r["api"] for r in rows) / len(rows), 4) if rows else None,
        )

    return dict(
        holdout=len(held),
        with_comparison=len(labeled),
        abstentions=len(labeled) - len(stable),
        including_ties=agreement(stable),
        decisive_only=agreement(decisive),
    )


def summary(events):
    return dict(
        count=len(events),
        agreement=calibration(events),
        parts={p: preference(events, p) for p in sorted({r["part"] for r in events})},
        held_out=sum(r["holdout"] for r in events),
        unrated=sum(r["human"] == "uncertain" for r in events),
    )


def recommendation(path, study, key):
    if not path:
        return None
    report = read(path)
    identifier = report.pop("id", None)
    if (
        report["format"] != "astra-evaluation-1"
        or identifier != fingerprint(report)
        or report["study"] != study.id
    ):
        raise ValueError("Stale or edited evaluation")
    if key not in report["results"]:
        raise ValueError("No comparison for this candidate")
    result = report["results"][key]["votes"].get("appeal")
    if result not in (*LABELS, "order_sensitive", "refused"):
        raise ValueError("Use an overall aesthetic comparison")
    return result


def snapshot(folder, study, key):
    folder.mkdir()
    write(folder / "recipe.json", {"character": [study.rows[key]]})
    write(folder / "project.json", read(study.folder / key / "project.json"))
    write(
        folder / "origin.json", dict(study=study.id, candidate=key, recipe_id=study.items[key]["recipe_id"])
    )


def record(
    study, out, *, ballot=None, key=None, selection=None, profile=None, holdout=False, evaluation=None
):
    if ballot is not None:
        if key is not None or selection is not None:
            raise ValueError("Use a ballot or a single manual choice")
        key, selection = vote(study, ballot)
    if key not in study.items or key == "base" or selection not in LABELS:
        raise ValueError("Choose one alternative ID and a human rating")
    if not study.items[key]["passed"] or not study.items["base"]["passed"]:
        raise ValueError("Use passing candidates for feedback")
    events = read_profile(profile)
    pair = pair_id(study, key)
    if any(r["pair"] == pair for r in events):
        raise ValueError("This design pair was already rated")
    api = recommendation(evaluation, study, key)
    event = dict(
        pair=pair,
        study=study.id,
        part=study.part,
        direction=study.items[key]["direction"],
        human=selection,
        api=api,
        holdout=holdout,
    )
    events.append(event)
    if out.is_symlink():
        raise ValueError("Use a new output directory")
    out.mkdir(parents=True, exist_ok=False)
    report = dict(format=SCHEMA, id=fingerprint(events), events=events, **summary(events))
    write(out / "profile.json", report)
    # A held-out vote must not feed back into the next design.
    selected = key if selection == "alternative" and not holdout else "base"
    snapshot(out / "best", study, selected)
    result = dict(
        output=str(out),
        selected=selected,
        recipe=str(out / "best" / "recipe.json"),
        profile=str(out / "profile.json"),
        count=len(events),
        part=study.part,
        preference=report["parts"][study.part],
        agreement=report["agreement"],
    )
    write(out / "selection.json", result)
    return result


def run(args):
    return record(
        Study(args.study),
        args.output,
        ballot=read(args.ballot) if args.ballot else None,
        key=args.id,
        selection=args.choice,
        profile=args.profile,
        holdout=args.holdout,
        evaluation=args.evaluation,
    )
