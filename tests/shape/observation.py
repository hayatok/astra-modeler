# SPDX-License-Identifier: GPL-3.0-or-later
"""Cross-tabulate pre-planned and supplementary visual checks after all choices."""

from other_views import verify


def group_results(primary, first, second):
    """Descriptive counts only. Inputs and type vary together."""
    from statistics import median

    verify(first, 1)
    verify(second, 2)
    picked = {row["case"]: row["winner"] for row in first + second}
    data = {}
    for part, rows in primary["cases"].items():
        by_type = {}
        for key, indices in [("position", (0,)), ("form", (1,)), ("both", (2, 3))]:
            part_rows = [row for i, row in enumerate(rows) if i % 4 in indices]
            by_type[key] = dict(
                n=len(part_rows),
                median=[
                    round(median(row[v]["error"] for row in part_rows), 6) for v in ("base", "prior", "new")
                ],
                ai=[
                    sum(picked[row["case"]] == which for row in part_rows)
                    for which in ("shape", "tie", "baseline")
                ],
            )
        data[part] = by_type
    counts = {k: {v: 0 for v in ("shape", "tie", "baseline")} for k in ("shape", "tie", "baseline")}
    exceptions = []
    for rows in primary["cases"].values():
        for row in rows:
            gain = round(row["prior"]["error"] - row["new"]["error"], 6)
            a = "shape" if gain > 0.05 else "baseline" if gain < -0.05 else "tie"
            b = picked[row["case"]]
            counts[a][b] += 1
            if a != b:
                exceptions.append(dict(case=row["case"], closer=a, choice=b))
    return dict(by_change=data, contour_by_choice=counts, disagreements=exceptions)
