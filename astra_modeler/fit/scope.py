# SPDX-License-Identifier: GPL-3.0-or-later
"""Separate measurement masks from the set of controls a proposal may touch."""

FRINGE = ("Crest", "Parting", "Wispy", "LeftArc", "RightArc", "Comma")
DEFAULT = FRINGE[:3]


def permitted(config):
    if config.get("format") != "astra-fit-1" or config.get("part") != "hair":
        raise ValueError("Choose a hair guide to select fringe locks")
    items = config.get("locks", list(DEFAULT))
    if (
        not isinstance(items, list)
        or not items
        or any(k not in FRINGE for k in items)
        or len(items) != len(set(items))
    ):
        raise ValueError("Use distinct supported fringe locks for hair")
    return list(items)


def subset(config, selection):
    allowed = permitted(config)
    if not selection or not isinstance(selection, (list, tuple)):
        raise ValueError("Choose at least one lock to move")
    if any(k not in allowed for k in selection) or len(set(selection)) != len(selection):
        raise ValueError("Select distinct locks from this guide only")
    return [k for k in allowed if k in selection]


def configure(guide, selection=None):
    """Keep the original mask stamp valid. The report independently binds this restriction."""
    if selection is not None:
        guide.locks = subset(guide.config, selection)
        guide.selected_locks = guide.locks
    return guide


def validate_patch(patch, selected):
    if selected is None:
        return
    locks = patch.get("hair", {}).get("locks", {})
    if (
        set(patch) != {"hair"}
        or set(patch["hair"]) != {"locks"}
        or not locks
        or not set(locks).issubset(selected)
    ):
        raise ValueError("The plan modifies controls outside the selected fringe locks")
