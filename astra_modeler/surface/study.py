# SPDX-License-Identifier: GPL-3.0-or-later
"""Run an image study without committing to the current Blender scene."""

from copy import deepcopy

import numpy as np

from ..character import templates
from ..character.construct import COMPONENTS, collection_name, layout, read_character
from ..diagnostics import evaluate
from ..motion import Changes, execute
from ..observe import dump, fresh
from ..projection import Camera, World
from ..spec import Project, fingerprint, identifier, keys
from . import briefs, portrait, sections


def _request(project, part, out, ids):
    available = [
        r["id"]
        for r in project.refs
        if project.status(r) == "accepted"
        and r.get("trust", "original") in ("original", "approved")
        and (not project.scope(r) or part in project.scope(r))
    ]
    if not available:
        return dict(status="missing_original")
    if ids is not None:
        if not isinstance(ids, list) or not ids or not all(i in available for i in ids):
            raise ValueError("Select eligible original panels in request_ids")
        available = ids
    if part and not project.data.get("coverage", {}).get("allow_isolation", True):
        return dict(status="isolation_disabled")
    q = briefs.plan(project, out, "normal_sheet", part, available)
    return dict(
        status=q["coverage"][part or "_all"]["status"],
        suggestions=[r["id"] for r in q["reference_requests"]],
    )


def _frames(after, row, targets):
    result = []
    for key, points in targets.items():
        all_points = np.vstack([points, after.group(after.resolve(key)).points])
        for view in ("front", dict(yaw=-39, pitch=4), "right"):
            cam = Camera.fit(
                all_points,
                view,
                size=364,
                distance=max(12.0, 32 * row.get("scale", 1)),
                span=1.2 * np.linalg.norm(np.ptp(all_points, axis=0)),
            )
            result.append(dict(**cam.record(), focus=key, context=False))
            if len(result) == 8:
                return result
    return result


def _scan(project, data, report, folder, request_ids):
    if not isinstance(data, list) or len(data) > 12:
        raise ValueError("Use up to 12 sets of sections")
    commands, shapes, issues = [], [], []
    for cfg in data:
        if not isinstance(cfg, dict) or "id" not in cfg:
            raise ValueError("Each group of sections needs its own ID")
        label = identifier(cfg["id"])
        if label in report["sections"]:
            raise ValueError("Duplicate section ID")
        if int(cfg.get("diagnostic", False) is True) + int("loft" in cfg) + int("fit" in cfg) != 1:
            raise ValueError("Choose one operation per scan: diagnostic=true, loft or fit")
        item, path = sections.measure(project, cfg, folder)
        report["sections"][label] = item
        if path is None:
            issues.append(item)
            if not cfg.get("diagnostic"):
                report["blocked"] = True
        elif "fit" in cfg:
            commands.append((item, cfg["fit"], path))
        elif "loft" in cfg:
            shapes.append(sections.loft(cfg["loft"], label, path))
    if issues:
        # One request per report. All blocked ranges are retained in JSON.
        report["next"] = _request(project, issues[0]["part"], folder, request_ids)
    return commands, shapes


def _adjust(row, commands):
    # A repeat run replaces its own stations. Preserve all hand-authored layers.
    labels = {item["id"] for item, _, _ in commands}
    retained = [p for p in row.get("profiles", []) if p.get("scan_id") not in labels]
    row["profiles"] = retained
    frame = layout(row)
    for item, cfg, path in commands:
        correction, item["fit"] = sections.fit(frame, cfg, path)
        retained.append(dict(scan_id=item["id"], **correction))
        frame = layout(row)
        if item["fit_lining"]:
            from .allowance import settle

            profile, item["allowance"] = settle(frame, item["id"])
            retained.append(profile)
            frame = layout(row)
    for item, cfg, path in commands:
        stats = item["fit"]
        after = sections.cross_section(frame, cfg["target"], np.array(stats["sample_z"]))
        stats.update(
            after=after.tolist(),
            after_rms=sections._rms(after - path),
            after_size_rms=sections._rms(2 * (after[:, 3:] - path[:, 3:])),
        )
        if stats["after_size_rms"] >= stats["before_size_rms"] + 1e-6:
            stats["warning"] = "Width and depth agreement declined. Check overlapping profiles."
    return retained


def _study(context, project, guide, folder, existing):
    keys(
        guide,
        ("format", "name", "face", "sections", "part", "quality", "request_ids"),
        ("format",),
        "surface study",
    )
    if guide["format"] != "astra-surface-1" or not ("face" in guide or guide.get("sections")):
        raise ValueError("Supply an astra-surface-1 guide with face or sections")
    if existing and ("part" in guide or "quality" in guide):
        raise ValueError("Part and quality are defined by the source Blender assembly")
    name = guide.get("name", "Character")
    collection_name(name)
    report = dict(
        format="astra-study-1",
        name=name,
        existing=existing,
        guide=fingerprint(guide),
        sections={},
        proposed=False,
        blocked=False,
    )
    commands, shapes = _scan(project, guide.get("sections", []), report, folder, guide.get("request_ids"))
    if report.get("next") and not (commands or shapes or "face" in guide):
        report["blocked"] = True
    if report["blocked"]:
        return report
    recipe, rebuild = {}, {}
    patterns = []
    if commands or "face" in guide:
        if existing:
            original = read_character(context, name)[1]["recipe"]
        else:
            original = templates.recipe(
                name, guide.get("part", "figure"), quality=guide.get("quality", "studio")
            )
        row = deepcopy(original)
        patch = dict(name=name, update=True)
        if "face" in guide:
            if "face" not in COMPONENTS[row.get("part", "head")]:
                raise ValueError("This assembly has no face")
            face = row.setdefault("face", {})
            field, report["face"] = portrait.fit(project, guide["face"], face, folder)
            face["normal_fit"] = field
            patch["face"] = dict(normal_fit=field)
            patterns.append(name + ".Face.*")
        if commands:
            crease_maps = [item["crease_map"] for item, _, _ in commands if "crease_map" in item]
            if crease_maps:
                if len(crease_maps) > 1 or "skirt" not in COMPONENTS[row.get("part", "head")]:
                    raise ValueError("Use one set of normal creases with a skirt assembly")
                patch["skirt"] = dict(crease_map=crease_maps[0], folds=len(crease_maps[0]["angles"]))
                row.setdefault("skirt", {}).update(patch["skirt"])
            patch["profiles"] = _adjust(row, commands)
            for item, cfg, _ in commands:
                patterns.append(name + "." + cfg["target"])
        if not existing or row != original:
            recipe["character"] = [patch if existing else row]
            rebuild["character"] = [row]
        else:
            report["already_applied"] = True
    if shapes:
        recipe["shapes"] = rebuild["shapes"] = shapes
    if not recipe:
        return report
    targets = {}
    if existing and "character" in recipe:
        before = World(context, paint=False)
        for key in dict.fromkeys(patterns):
            targets[key] = before.group(before.resolve(key)).points.copy()
    checks = templates.project(row) if "character" in recipe else {}
    with Changes(context) as txn:
        data = execute(context, txn, Project(), recipe, folder)
        report["proposed"] = True
        report["created"] = len(data.get("created", []))
        if "character" in recipe:
            receipt = data["character"][0]
            if receipt["recipe"] != row:
                raise ValueError("Rebuild settings do not match adjusted character")
            report["updated"] = receipt["updated"]
            report["proposed_checks"] = evaluate(World(context, Project(checks), paint=False))
        if targets:
            frames = _frames(World(context, paint=False), row, targets)
            dump(folder / "variants.json", dict(frames=frames, variants=[dict(id="surface", **recipe)]))
    dump(folder / "recipe.json", recipe)
    dump(folder / "rebuild.json", rebuild)
    dump(folder / "project.json", checks)
    return report


def run(context, project, guide, out, existing=True):
    with fresh(out) as folder:
        report = _study(context, project, guide, folder, existing)
        dump(folder / "guide.json", guide)
        dump(folder / "report.json", report)
        result = dict(
            report=str(out / "report.json"), proposed=report["proposed"], blocked=report["blocked"]
        )
        result["scans"] = {
            k: dict(measured=r["measured"], total=r["total"], status=r["status"])
            for k, r in report["sections"].items()
        }
        for key in ("recipe", "rebuild", "variants", "requests", "project"):
            file = key + ".json"
            if (folder / file).is_file():
                result[key if key != "requests" else "queue"] = str(out / file)
        if "face" in report:
            result["normal_angle_deg"] = [report["face"][s]["mean"] for s in ("before", "after")]
        result["checks"] = {k: v["status"] for k, v in report.get("proposed_checks", {}).items()}
        return result
