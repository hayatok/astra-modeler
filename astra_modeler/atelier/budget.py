# SPDX-License-Identifier: GPL-3.0-or-later
"""The recipe budget counts explicit paths, including overrides, not generated locks."""

import math

from ..spec import InputError

MAX_LOCKS = 160
MAX_BONES = 80
FIELDS = ("x", "depth", "row", "half_width", "thickness")


def count(locks, styles):
    return {
        "paths": len(locks),
        "extra_bones": sum(v.get("segments", 0) for v in styles.values()),
        "followers": sum("follow" in v for v in styles.values()),
    }


def declared(recipe):
    """Useful also while one of the paths is malformed. Capacity never goes negative."""
    locks = recipe.get("locks", {})
    locks = locks if isinstance(locks, dict) else {}
    styles = recipe.get("lock_style", {})
    styles = styles if isinstance(styles, dict) else {}
    valid = {
        k: v
        for k, v in styles.items()
        if k in locks
        and isinstance(v, dict)
        and type(v.get("segments", 0)) is int
        and v.get("segments", 0) >= 0
    }
    used = count(locks, valid)
    limits = dict(paths=MAX_LOCKS, extra_bones=MAX_BONES)
    return dict(
        used=used,
        limits=limits,
        remaining={key: max(0, limit - used[key]) for key, limit in limits.items()},
        over={key: used[key] - limit for key, limit in limits.items() if used[key] > limit},
    )


def paths(recipe):
    budget = declared(recipe)
    locks = recipe.get("locks", {})
    if not isinstance(locks, dict) or len(locks) > MAX_LOCKS:
        raise InputError("hair_paths", f"Use an object with up to {MAX_LOCKS} lock paths", budget=budget)
    result = {}
    for name, path in locks.items():
        if (
            not isinstance(name, str)
            or not name.isascii()
            or not name.isalnum()
            or not 1 <= len(name) <= 16
        ):
            raise InputError(
                "lock_name", f"{name!r}: use 1 to 16 ASCII letters or digits", lock=name, budget=budget
            )
        if not isinstance(path, list) or not 3 <= len(path) <= 36:
            raise InputError(
                "lock_length", f"{name}: each lock needs 3 to 36 knots", lock=name, budget=budget
            )
        rows = []
        for i, row in enumerate(path):

            def invalid(field, value, expected):
                detail = repr(value)[:100]
                raise InputError(
                    "lock_point",
                    f"locks.{name}[{i}].{field}: expected {expected}, got {detail}",
                    lock=name,
                    point=i + 1,
                    index=i,
                    field=field,
                    column=FIELDS.index(field) if field in FIELDS else None,
                    expected=expected,
                    actual_type=type(value).__name__,
                    actual=detail,
                    budget=budget,
                )

            if not isinstance(row, (list, tuple)) or len(row) != 5:
                invalid("knot", row, "five values (x, depth, row, half_width, thickness)")
            for j, val in enumerate(row):
                if j < 3:
                    lo, hi = -700, 700
                else:
                    lo, hi = 0, (80 if j == 3 else 50) if i < len(path) - 1 else 0
                positive = j >= 3 and hi
                if type(val) not in (int, float) or not lo <= val <= hi or positive and not val:
                    invalid(
                        FIELDS[j],
                        val,
                        "0 at the tip" if hi == 0 else f"number in {'(' if positive else '['}{lo}, {hi}]",
                    )
            if rows and math.dist(rows[-1][:3], row[:3]) < 0.1:
                invalid("position", row[:3], "at least 0.1 units from previous control")
            rows.append(list(map(float, row)))
        result[name] = rows
    return result


def validate_styles(recipe):
    styles = recipe["lock_style"]
    if sum(v.get("segments", 0) for v in styles.values()) > MAX_BONES:
        raise InputError("hair_bones", f"Use up to {MAX_BONES} extra hair bones", budget=declared(recipe))
    for key, style in styles.items():
        if "follow" not in style:
            continue
        master = style["follow"]
        if (
            master == key
            or style.get("segments")
            or styles.get(master, {}).get("follow")
            or (
                not styles.get(master, {}).get("segments")
                and not automatic(master, recipe["hair"]["style"])
                and recipe["hair"]["construction"] != "contour"
            )
        ):
            raise InputError(
                "hair_follow",
                f"{key}: choose one moving master lock and no extra segments",
                lock=key,
                master=master,
                budget=declared(recipe),
            )


def automatic(name, style):
    """Return (shared chain, bone count). Availability is checked against the completed plan."""
    if style == "free":
        return None
    if name in ("LTendril", "RTendril"):
        return name, 2
    if style in ("bob", "flow") and name.startswith("Fan"):
        return name, 3
    if style == "tail" and name.startswith("Tail"):
        return "Ponytail", 4
    if style == "braids" and name.startswith(("WeaveL", "WeaveR")):
        return "Plait" + name[5], 6
    return None


def planned(layout):
    """Count each chain once in its first owner's region, including shared braids and tails."""
    regions = {}
    chains = {}
    for name, rec in layout.records.items():
        zone = rec["zone"]
        row = regions.setdefault(
            zone,
            dict(locks=0, primary=0, secondary=0, accent=0, generated_bones=0, extra_bones=0, followers=0),
        )
        row["locks"] += 1
        row[rec["rank"]] += 1
        authored = "segments" in layout.annotations.get(name, {})
        row["extra_bones" if authored else "generated_bones"] += rec["segments"]
        row["followers"] += int("follow" in rec)
        built = automatic(name, layout.cfg["style"])
        if built and built[0] not in chains:
            chains[built[0]] = built[1]
            row["generated_bones"] += built[1]
    budget = declared(
        dict(
            locks={k: True for k, rec in layout.records.items() if rec["edited"]},
            lock_style=layout.annotations,
        )
    )
    generated = sum(row["generated_bones"] for row in regions.values())
    masters = [
        k
        for k, r in layout.records.items()
        if not r["parent"] and (r["segments"] or automatic(k, layout.cfg["style"]))
    ]
    return dict(
        **budget,
        total_locks=len(layout.records),
        masters=masters,
        total_hair_bones=generated + budget["used"]["extra_bones"],
        generated_bones=generated,
        regions=regions,
    )
