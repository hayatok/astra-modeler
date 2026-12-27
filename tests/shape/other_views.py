# SPDX-License-Identifier: GPL-3.0-or-later
"""Supplementary AI inspection of the two-input cases. Run after the original ballots."""

import argparse
import json
from pathlib import Path

import ballots


def prepare():
    jobs = ballots.allocate()
    for row in jobs:
        row["case"] = row["case"][:4] + f"{int(row['case'][4:]) + 1:02}"
    return jobs


def verify(rows, start):
    assert {v["case"] for v in rows} == {
        f"{part}{i:02}" for part in ("eyes", "hair") for i in range(start, 25, 2)
    }
    assert all(set(v["sides"]) == {"baseline", "shape"} for v in rows)
    keys = [dict(case=v["case"], sides=v["sides"]) for v in rows]
    answers = [dict(pick=v["pick"], note=v["note"]) for v in rows]
    assert ballots.tally(keys, answers) == rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("key", type=Path)
    opts = parser.parse_args()
    with opts.key.open("x", encoding="utf-8") as f:
        json.dump(prepare(), f)
