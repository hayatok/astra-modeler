# SPDX-License-Identifier: GPL-3.0-or-later
"""Build an offline fringe picker from a calibrated Fit export using stdlib Python."""

import argparse
import base64
import json
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DEFAULT_LOCKS = ("Crest", "Parting", "Wispy")


def locked(report):
    return report.get("selected_locks", report["guide"].get("locks", list(DEFAULT_LOCKS)))


def verify(report):
    from astra_modeler.fit import decision
    from astra_modeler.spec import fingerprint, identifier, unique

    if report.get("format") != "astra-fit-report-1" or report.get("id") != fingerprint(
        {k: v for k, v in report.items() if k != "id"}
    ):
        raise ValueError("Incomplete or changed Fit report")
    if report["stage"] or report["mode"] not in ("measure", "suggest") or report["part"] != "hair":
        raise ValueError("Use an unstaged hair measurement or suggestion report")
    if (
        report["edited"]
        or report["corrections"]
        or any("mask" in t["source"] for t in report["guide"]["targets"])
    ):
        raise ValueError(
            "External masks and corrections need their own guide. Use an unedited color study."
        )
    unique(report["targets"])
    unique(report["candidates"])
    if fingerprint([report["frames"], report["guide"], report["targets"]]) != report["stamp"]:
        raise ValueError("Reference or guide stamp has changed")
    from astra_modeler.fit.scope import subset

    locks = subset(report["guide"], locked(report))
    if (
        not isinstance(locks, list)
        or not 1 <= len(locks) <= 6
        or len(set(map(identifier, locks))) != len(locks)
    ):
        raise ValueError("Expected distinct locks")
    base, *items = report["candidates"]
    if base["id"] != "base" or base["recipe_id"] != report["source"] or base["blocked"]:
        raise ValueError("Use a measurable original baseline")
    if report["mode"] == "measure" and items:
        raise ValueError("Unexpected measurement candidates")
    if any(item["id"] not in ("r1-full", "r1-half", "r1-quarter") for item in items):
        raise ValueError("Use the first round only (--rounds 1)")
    for item in [base, *items]:
        if item["blocked"] != decision.blocked(
            SimpleNamespace(**report), item["targets"], dict(checks=item["checks"])
        ):
            raise ValueError("Inconsistent 3D or measurement checks")
        if item is base:
            continue
        if not item.get("rig", {}).get("preserve") or not base.get("rig", {}).get("preserve"):
            raise ValueError("Use the default bone hierarchy protection with a full character")
        patch = item["patch"]
        if (
            set(patch) != {"hair"}
            or set(patch["hair"]) != {"locks"}
            or not set(patch["hair"]["locks"]).issubset(locks)
        ):
            raise ValueError("Proposal changes an unselected component")
        replay = {
            k: v
            for k, v in item.items()
            if k not in ("eligible", "reasons", "comparisons", "rig_delta", "stability")
        }
        decision.evaluate(SimpleNamespace(**report), base, base, replay)
        if replay != item:
            raise ValueError("Proposal decision did not reproduce")


def comparable(report):
    """The only varying input is the movable set. The measured area stays fixed."""
    keys = ("source", "part", "frames", "targets", "limits", "backend", "blender", "stability_px")
    return {
        **{k: report.get(k) for k in keys},
        "guide": {k: v for k, v in report["guide"].items() if k != "locks"},
        "baseline": report["candidates"][0]["files"],
    }


def cases(reports, target=None):
    from astra_modeler.spec import identifier

    first = reports[0]
    for trial in reports:
        verify(trial)
    fits = [
        t
        for t in first["targets"]
        if t["role"] == "fit" and t["goal"] == "contour" and (not target or t["id"] == target)
    ]
    if len(fits) != 1:
        raise ValueError("Choose one fitting contour with --target")
    region = fits[0]
    key = region["id"]
    identifier(region["ref"])
    locks = locked(first)
    base = first["candidates"][0]["targets"][key]
    result = {}
    expected = comparable(first)
    for report in reports:
        names = locked(report)
        if not set(names).issubset(locks) or comparable(report) != expected:
            raise ValueError("Mismatch in baseline, camera, measurement, backend or available locks")
        code = sum(1 << locks.index(k) for k in names)
        if code in result:
            raise ValueError("Repeated set of locks")
        items = []
        for candidate in report["candidates"][1:]:
            stats = candidate["targets"][key]
            check = candidate.get("stability", {})
            items.append(
                dict(
                    id=candidate["id"],
                    distance=stats["contour_px"],
                    iou=stats["iou"],
                    loss=candidate["comparisons"][0]["max_visibility_loss"],
                    rig=candidate["rig_delta"]["status"],
                    stability=[check["passes"], check["total"]] if check else None,
                    eligible=candidate["eligible"],
                    reasons=candidate["reasons"],
                )
            )
        result[code] = dict(id=report["id"], rows=items, stop=report["stop"], mode=report["mode"])
    return dict(
        guide=first["guide"],
        locks=locks,
        region=region,
        fringe=base.get("fringe", {}),
        distance=base["contour_px"],
        choices=result,
        stable=bool(first.get("stability_px")),
    )


def load(folders, target=None):
    from astra_modeler.spec import read
    from astra_modeler.studio.records import local, png, verified

    if not 1 <= len(folders) <= 63:
        raise ValueError("Expected 1–63 Fit folders")
    reports = [read(local(folder, "fit.json")) for folder in folders]
    data = cases(reports, target)
    base = folders[0] / "base"
    files = reports[0]["candidates"][0]["files"]
    pieces = verified(local(base, "pieces.json"), files["pieces.json"])
    data["names"] = json.loads(pieces.read_text(encoding="utf-8"))
    if not isinstance(data["names"], list) or not all(isinstance(n, str) for n in data["names"]):
        raise ValueError("Invalid part list")
    ref = data["region"]["ref"]
    cam = reports[0]["frames"][ref]["camera"]
    for kind in ("preview", "ids"):
        key = ref + "." + kind + ".png"
        raw = png(local(base, key), files[key])
        w, h = [int.from_bytes(raw[i : i + 4], "big") for i in (16, 20)]
        if (w, h) != (cam["width"], cam["height"]) or w * h > 6_000_000:
            raise ValueError("Image dimensions differ from the calibrated view")
        data[kind] = "data:image/png;base64," + base64.b64encode(raw).decode("ascii")
    return data


def fragment(data):
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    encoded = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).replace(
        "<", r"\u003c"
    )
    return template.replace("/*DATA*/", encoded)


def render(data):
    return (
        """<!doctype html><html lang="ja"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'none'; base-uri 'none'; form-action 'none'">
<title>毛束選択の試作 | Astra Modeler</title>
<style>body{margin:0;background:#eef3f6}main{max-width:980px;margin:auto;padding:clamp(14px,4vw,56px)}
main>p{font:700 12px Arial,sans-serif;color:#185a5c;letter-spacing:.1em;margin:0 0 16px}</style>
<body><main><p>ASTRA MODELER　 /　REFERENCE FIT</p>"""
        + fragment(data)
        + "</main></body></html>\n"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "folders", nargs="+", type=Path, help="Primary Fit directory first, then optional subset runs"
    )
    parser.add_argument("--target", help="A fitting contour ID if there are several")
    parser.add_argument("-o", "--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        page = render(load(args.folders, args.target))
        if args.output.suffix.lower() != ".html":
            raise ValueError("Choose a new HTML file")
        with args.output.open("x", encoding="utf-8") as handle:
            handle.write(page)
    except (ValueError, OSError, KeyError, TypeError, IndexError) as error:
        parser.error(str(error))
    print(args.output)


if __name__ == "__main__":
    main()
