# SPDX-License-Identifier: GPL-3.0-or-later
"""Small fixtures for the published judgement protocol."""

import itertools
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from face_judge import METHODS, SUBJECTS, WEIGHTS, rank, scores, tally


def main():
    for order in itertools.permutations(METHODS):
        for text, expected in (
            ("1>2>3", (100, 50, 0)),
            ("1=2=3", (50, 50, 50)),
            ("3>2=1", (25, 25, 100)),
            ("1=3>2", (75, 0, 75)),
        ):
            points = scores(rank(order, text))
            assert tuple(points[k] for k in order) == expected
    for bad in ("1>2", "1>2>2", "1=3>4", "3>1>>2"):
        try:
            rank(METHODS, bad)
        except (ValueError, AssertionError):
            pass
        else:
            raise AssertionError(bad)
    table = {f"{t}-{n}": METHODS for t in WEIGHTS for n in SUBJECTS}
    votes = {key: ["1=2=3", "tie"] for key in table}
    result = tally(table, votes)
    assert result["ranking"] == list(METHODS)
    assert set(result["headline"].values()) == {50.0}
    for key in table:
        if key.endswith(("Wash", "Cel", "Jewel")):
            votes[key] = ["3>2>1", "synthetic sample"]
    result = tally(table, votes)
    assert result["headline"]["form"] == 62.5 and result["equal_sheets"]["form"] == 75.0
    assert all(value == 50.0 for value in result["leave_one_out"]["Nao"].values())
    assert result["comparisons"]["form"] == {"win": 18, "tie": 18, "loss": 0}
    votes["reference-Mio"] = ["2>3>1", "synthetic sample"]
    assert tally(table, votes)["subjects"]["Mio"]["total"]["shade"] == 72.5
    print("Order, ties, weighting and sensitivity pass")


if __name__ == "__main__":
    main()
