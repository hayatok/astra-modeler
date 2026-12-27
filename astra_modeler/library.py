# SPDX-License-Identifier: GPL-3.0-or-later
"""Reference library, explicit acceptance and traceable handoff to an agent."""

import copy
import json
import shutil
import zipfile
from pathlib import Path

import numpy as np

from .observe import dump, fresh
from .projection import basis
from .registration import crop_slice, image_data
from .spec import Project, digest, fingerprint, identifier, keys, number, read, vector


def _dimensions(path):
    pixels, _ = image_data(path)
    return [int(x) for x in pixels.shape[1::-1]]


def _assets(project, folder):
    """Write a portable snapshot. References with identical bytes share an asset."""
    dest = folder / "assets"
    dest.mkdir()
    data = copy.deepcopy(project.data)
    for item in data["references"]:
        for field in ("image", "mask"):
            if field not in item:
                continue
            p = project.asset(item, field)
            sha = digest(p)
            target = dest / (sha + p.suffix.lower())
            if not target.exists():
                dimensions = _dimensions(p)
                shutil.copyfile(p, target)
                if digest(target) != sha:
                    raise ValueError("Source file changed while copying")
            else:
                dimensions = _dimensions(target)
            if field == "image":
                crop_slice(item, dimensions)
                item["dimensions"] = dimensions
            item[field] = target.relative_to(folder).as_posix()
            item["sha256" if field == "image" else field + "_sha256"] = sha
    dump(folder / "project.json", data)
    return data


def _spans(active):
    busy = active.sum(0) >= max(2, active.shape[0] * 0.003)
    seq = np.diff(np.pad(busy.astype(int), 1))
    lo, hi = np.where(seq == 1)[0], np.where(seq == -1)[0]
    spans = []
    for x, y in zip(lo, hi):
        if spans and x - spans[-1][1] < max(6, active.shape[1] * 0.006):
            spans[-1][1] = int(y)
        else:
            spans.append([int(x), int(y)])
    spans = [(a, b) for a, b in spans if b - a >= active.shape[1] * 0.06]
    if not 2 <= len(spans) <= 8:
        return [(0, active.shape[1])]
    cuts = [0] + [(left[1] + right[0]) // 2 for left, right in zip(spans, spans[1:])] + [active.shape[1]]
    return list(zip(cuts, cuts[1:]))


def inspect_sheet(path):
    """Suggest regions separated by rows or columns of whitespace. Never change pixels."""
    path = Path(path)
    rgb, alpha = image_data(path)
    active = (rgb.min(axis=2) < 233) & (alpha > 0.25)
    h, w = active.shape
    boxes = []
    # Split rows first so a long elevation can sit above two smaller views.
    for y0, y1 in _spans(active.T):
        for x0, x1 in _spans(active[y0:y1]):
            if min(y1 - y0, x1 - x0) >= 8:
                boxes.append([x0, y0, x1 - x0, y1 - y0])
    return dict(
        format="astra-regions-1",
        sha256=digest(path),
        dimensions=[w, h],
        suggested_crops=boxes if 2 <= len(boxes) <= 12 else [],
        note="Possible panels, top left [x, y, width, height]. Check bounds and actual direction before use.",
    )


def panel_hints(path):
    return inspect_sheet(path)["suggested_crops"]


def regions(path, output):
    """A standalone read-only check for agents before registering the first angle."""
    rec = inspect_sheet(path)
    rec["metadata"] = []
    with fresh(output) as dest:
        for i, region in enumerate(rec["suggested_crops"], 1):
            try:
                crop_slice(dict(crop=region), rec["dimensions"])
            except ValueError:
                rec["metadata"].append(None)
                continue
            name = f"region-{i:02d}.json"
            dump(dest / name, dict(crop=region))
            rec["metadata"].append(name)
        dump(dest / "regions.json", rec)
    return rec


def consistency(project):
    """Check declared features and fixed-camera marker reprojection, without inferring content."""
    conflicts = []
    values = {}
    warnings = []
    by_feature = {}

    def put(key, value, source):
        if key in values and values[key][0] != value:
            previous, authority = values[key]
            conflicts.append(
                dict(
                    type="feature",
                    key=key,
                    expected=previous,
                    observed=value,
                    source=authority,
                    reference=source,
                )
            )
        else:
            values[key] = (value, source)

    for k, v in project.data["features"].items():
        put(k, v, "project")
    for part, rule in project.parts.items():
        for k, v in rule.get("features", {}).items():
            put(part + "." + k, v, "@" + part)

    def rank(ref):
        return (
            project.status(ref) != "accepted",
            {"original": 0, "approved": 1, "generated": 2}[ref.get("trust", "original")],
        )

    dimensions = {}
    for ref in sorted(project.refs, key=rank):
        id_ = ref["id"]
        if project.status(ref) == "rejected":
            continue
        path = project.asset(ref)
        if path not in dimensions:
            dimensions[path] = _dimensions(path)
        actual = dimensions[path]
        if "dimensions" in ref and ref["dimensions"] != actual:
            raise ValueError(f"{id_}: image dimensions changed")
        crop = crop_slice(ref, actual)
        if "mask" in ref:
            sub = [s.stop - s.start for s in reversed(crop)]
            if _dimensions(project.asset(ref, "mask")) not in (actual, sub):
                raise ValueError(f"{id_}: mask dimensions mismatch")
        if ref.get("trust") == "generated" and "crop" not in ref:
            panels = panel_hints(path)
            if panels:
                warnings.append(
                    dict(
                        reference=id_,
                        reason="Possible multi-view sheet. Verify crop and direction.",
                        suggested_crops=panels,
                    )
                )
        for k, v in ref.get("features", {}).items():
            if project.status(ref) == "accepted":
                put(k, v, id_)
            elif k in values and values[k][0] != v:
                conflicts.append(
                    dict(
                        type="feature",
                        key=k,
                        expected=values[k][0],
                        observed=v,
                        source=values[k][1],
                        reference=id_,
                    )
                )
        if ref.get("trust") == "generated" and not ref.get("camera_confirmed", False):
            warnings.append(
                dict(reference=id_, reason="Unverified direction. Excluded from numeric comparisons.")
            )
        if project.measurable(ref) and "scale" in ref and "center" in ref:
            scale = number(ref["scale"], 1e-9)
            center = np.array(vector(ref["center"]))
            axes = basis(ref.get("view", "front"))[:2] * np.array([[1], [-1]])
            origin = np.array([s.stop - s.start for s in crop[::-1]]) * 0.5
            for m in ref.get("landmarks", []):
                token = m.get("label")
                if not token:
                    continue
                pixel = np.array(vector(m["pixel"], 2))
                rhs = pixel - origin + (axes @ center) * scale
                by_feature.setdefault(token, []).append((id_, axes * scale, rhs, ref.get("tolerance", 4)))
    for label, rows in by_feature.items():
        if len(rows) < 2:
            continue
        a = np.concatenate([r[1] for r in rows])
        b = np.concatenate([r[2] for r in rows])
        position = np.linalg.lstsq(a, b, rcond=None)[0]
        residual = np.linalg.norm((a @ position - b).reshape(-1, 2), axis=1)
        if any(v > r[3] for v, r in zip(residual, rows)):
            conflicts.append(
                dict(
                    type="marker",
                    key=label,
                    references=[r[0] for r in rows],
                    reprojection_px=residual.tolist(),
                )
            )
    return dict(
        conflicts=conflicts,
        warnings=warnings,
        valid=[r["id"] for r in project.refs if project.status(r) == "accepted"],
        pending=[r["id"] for r in project.refs if project.status(r) == "pending"],
        rejected=[r["id"] for r in project.refs if project.status(r) == "rejected"],
    )


def _export(project, output, changed=None, *, block=False):
    project = Project(project.data, project.root)
    report = consistency(project)
    # Show pending feature discrepancies without letting a provisional reply
    # veto a primary drawing. Approval re-checks it as accepted evidence.
    if block and any(
        (
            not changed
            or item.get("reference") == changed
            or changed in item.get("references", [])
            or item.get("source") == changed
        )
        for item in report["conflicts"]
        if item.get("reference") not in report["pending"]
    ):
        raise ValueError(f"Reference contradicts existing evidence: {report['conflicts']}")
    with fresh(output) as folder:
        data = _assets(project, folder)
        dump(folder / "consistency.json", report)
    return dict(
        project=str(Path(output) / "project.json"), digest=fingerprint(data), changed=changed, **report
    )


def snapshot(project, output):
    """Save a validated, self-contained revision without changing the input project."""
    return _export(project, output)


def _append(project, image, name, view, info, *, origin, request_id=None):
    path = Path(image).resolve()
    row = dict(
        id=identifier(name),
        image=str(path),
        sha256=digest(path),
        view=view,
        trust=origin,
        status="pending" if origin == "generated" else "accepted",
    )
    if request_id is not None:
        row["request"] = request_id
    if info:
        keys(
            info,
            (
                "features",
                "scope",
                "isolated",
                "landmarks",
                "crop",
                "center",
                "scale",
                "fit",
                "threshold",
                "background",
                "components",
                "anchors",
                "description",
                "notes",
                "mask",
                "tolerance",
                "edges",
                "purpose",
            ),
            location="reference metadata",
        )
        row.update(copy.deepcopy(info))
        if "mask" in info:
            row["mask"] = str(Path(info["mask"]).resolve())
    basis(view)
    project.refs.append(row)
    return row


def _request(project, queue, request):
    from .requests import planning_context, revision_info

    if queue is None:
        raise ValueError("--request requires --queue pointing to requests.json")
    data = read(queue)
    if data.get("format") != "astra-requests-1":
        raise ValueError("Expected an Astra reference request manifest")
    if data["project"] != fingerprint(project.data):
        # A library may already contain a reply to a different item in this queue.
        if not any(r.get("queue") == data["project"] for r in project.data["requests"]) or data.get(
            "context"
        ) != planning_context(project):
            raise ValueError("Stale request queue. Analyze this project again.")
    item = next((r for r in data["reference_requests"] if r["id"] == request), None)
    if not item or any(r["id"] == request for r in project.data["requests"]):
        raise ValueError("Missing or already answered request")
    payload = {k: item[k] for k in ("part", "kind", "view", "sources")}
    if "focus_points" in item:
        from .character.advice import focus_text

        if item["kind"] != "isolated" or not item.get("depth_from"):
            raise ValueError("Invalid landmark request")
        focus_text(item["part"], item["focus_points"])
        payload["focus_points"] = item["focus_points"]
    if "depth_from" in item:
        if not isinstance(item["depth_from"], str) or item["depth_from"] not in {
            s["id"] for s in item["sources"]
        }:
            raise ValueError("Invalid depth source in request")
        payload["depth_from"] = item["depth_from"]
    revision = {}
    if "retry_of" in item:
        previous, revision = revision_info(project, item["previous_reply"], item["feedback"])
        if (
            previous["id"] != item["retry_of"]
            or previous.get("depth_from") != item.get("depth_from")
            or previous.get("focus_points") != item.get("focus_points")
            or any(item[k] != previous[k] for k in ("part", "kind", "view"))
        ):
            raise ValueError("Replacement does not match original request")
        payload.update(revision)
    if "ref-" + fingerprint(payload)[:14] != request:
        raise ValueError("Request ID no longer matches parameters")
    from .surface.briefs import isolated

    if item.get("isolated") != isolated(item["kind"], item["part"]):
        raise ValueError("Request isolation setting contradicts its kind")
    for asset in item["sources"]:
        old = next((r for r in project.refs if r["id"] == asset["id"]), None)
        if (
            old is None
            or old.get("trust", "original") == "generated"
            or project.status(old) != "accepted"
            or digest(project.asset(old)) != asset["sha256"]
            or old.get("crop") != asset.get("crop")
        ):
            raise ValueError("Reference source changed")
    return data, item, revision


def pack(project, output, queue, request):
    """Portable agent briefing for one request. Never include a project or a .blend."""
    from .requests import request as prompt

    _, item, revision = _request(project, queue, request)
    previous = prompt(
        project,
        item["part"],
        item["kind"],
        item["view"],
        item["reason"],
        item["priority"],
        item["sources"],
        score=item["expected_gain"],
        revision=revision,
        depth_from=item.get("depth_from"),
        focus_points=item.get("focus_points"),
    )
    if any(item.get(k) != v for k, v in previous.items()):
        raise ValueError("Request details changed. Analyze the project again.")
    brief = dict(
        format="astra-image-brief-1", request=previous, inputs={}, suggested_filename=request + ".png"
    )
    refs = {r["id"]: r for r in project.refs}
    seen = {}
    name = request + ".zip"
    size = 0
    with (
        fresh(output) as folder,
        zipfile.ZipFile(folder / name, "x", compression=zipfile.ZIP_DEFLATED) as z,
    ):
        for asset in previous["sources"]:
            source = refs[asset["id"]]
            path = project.asset(source)
            sha = asset["sha256"]
            if sha not in seen:
                _dimensions(path)
                size += path.stat().st_size
                if size > 256 * 1024**2:
                    raise ValueError("Originals exceed the 256 MiB per-brief limit")
                rel = f"originals/{len(seen) + 1:02d}{path.suffix.lower()}"
                z.write(path, rel)
                if digest(path) != sha:
                    raise ValueError("Source image changed while preparing a brief")
                seen[sha] = rel
            asset["image"] = seen[sha]
            asset["view"] = source.get("view", "front")
            brief["inputs"][asset["id"]] = seen[sha]
        if "guide" in item:
            root = Path(queue).resolve().parent
            guide = root / (request + ".png")
            if (
                item["guide"] != guide.name
                or guide.is_symlink()
                or not guide.is_file()
                or guide.stat().st_size > 2 * 1024**2
                or digest(guide) != item.get("guide_sha256")
            ):
                raise ValueError("Missing or changed view guide. Analyze again.")
            _dimensions(guide)
            brief["guide"] = "camera.png"
            brief["guide_sha256"] = item["guide_sha256"]
            z.write(guide, brief["guide"])
        z.writestr("brief.json", json.dumps(brief, ensure_ascii=False, indent=2) + "\n")
        z.writestr("prompt.txt", previous["suggested_prompt"] + "\n")
        z.writestr(
            "README.txt",
            "Astra Modeler / one supplementary reference\n"
            "brief.json describes the request. Original image paths are relative to this folder.\n"
            "Use camera.png only for direction if present. The original drawings take priority.\n"
            "Return the image with the request ID. Do not modify the originals.\n\n"
            "この資料は追加の設定画を依頼するためのものです。作画を担当する方は、brief.json の依頼 ID と視点、原画、prompt.txt の内容を確認します。\n"
            "camera.png は角度の見本です。色や形の基準には原画を使います。担当者は作成した画像に依頼 ID を添えて返します。\n"
            "依頼者は元の requests.json とプロジェクトを使って返答を登録します。\n",
        )
    return dict(
        archive=str(Path(output) / name),
        request=request,
        original_files=len(seen),
        includes_guide="guide" in brief,
    )


def register(
    project,
    output,
    image,
    *,
    name=None,
    view=None,
    metadata=None,
    request=None,
    queue=None,
    origin="original",
):
    """A reply to a request is always provisional, regardless of CLI defaults."""
    p = Project(copy.deepcopy(project.data), project.root)
    if request is not None:
        data, item, revision = _request(project, queue, request)
        if view is not None:
            raise ValueError("Use the original requested angle. Correct it on review.")
        view = item["view"]
        name = name or request
        origin = "generated"
        p.data["requests"].append(
            dict(
                id=request,
                part=item["part"],
                kind=item["kind"],
                view=view,
                queue=data["project"],
                sources=item["sources"],
                **revision,
            )
        )
        if "depth_from" in item:
            p.data["requests"][-1]["depth_from"] = item["depth_from"]
        if "focus_points" in item:
            p.data["requests"][-1]["focus_points"] = item["focus_points"]
    elif queue is not None:
        raise ValueError("--queue requires --request")
    row = _append(
        p, image, name or "original", view or "front", metadata, origin=origin, request_id=request
    )
    if request is not None:
        row["scope"] = [item["part"]] if item["part"] else []
        row["isolated"] = item["isolated"]
        row["sources"] = [s["id"] for s in item["sources"]]
        row["kind"] = item["kind"]
    if origin == "generated":
        if any(digest(project.asset(r)) == row["sha256"] for r in project.refs):
            raise ValueError("This image is already in the reference library")
        row["camera_confirmed"] = False
        row.setdefault("purpose", "structure")
    return _export(p, output, row["id"], block=origin != "generated")


def panel(project, output, source, *, name, view, metadata):
    """Register another panel of a generated sheet. The pixels and provenance are shared."""
    p = Project(copy.deepcopy(project.data), project.root)
    ref = next((r for r in p.refs if r["id"] == source), None)
    if not ref or ref.get("trust") != "generated" or p.status(ref) == "rejected":
        raise ValueError("Choose a registered, non-rejected generated sheet")
    if not metadata or "crop" not in metadata or not view:
        raise ValueError("Specify an explicit view and a crop for the additional panel")
    path = p.asset(ref)
    crop_slice(metadata, _dimensions(path))
    if any(p.asset(r) == path and r.get("crop") == metadata["crop"] for r in p.refs):
        raise ValueError("This panel is already registered")
    row = _append(p, path, name, view, metadata, origin="generated", request_id=ref.get("request"))
    row["sources"] = [source]
    for key in ("scope", "kind", "isolated"):
        if key in ref:
            row[key] = copy.deepcopy(ref[key])
    row["camera_confirmed"] = False
    row.setdefault("purpose", "structure")
    return _export(p, output, row["id"])


def decide(project, output, name, accept, *, view=None, confirm_camera=False, notes=None, metadata=None):
    p = Project(copy.deepcopy(project.data), project.root)
    record = next((r for r in p.refs if r["id"] == name), None)
    if not record or record.get("trust") != "generated":
        raise ValueError("Only generated references can be reviewed here")
    if type(accept) is not bool:
        raise ValueError("Supply an explicit decision")
    if type(confirm_camera) is not bool:
        raise ValueError("confirm_camera must be a boolean")
    if not accept and (confirm_camera or view or metadata):
        raise ValueError("Cannot calibrate a rejected reference")
    if metadata:
        keys(
            metadata,
            (
                "features",
                "crop",
                "center",
                "scale",
                "fit",
                "threshold",
                "background",
                "components",
                "anchors",
                "landmarks",
                "tolerance",
                "edges",
                "purpose",
            ),
            location="review",
        )
        record.update(copy.deepcopy(metadata))
    if view:
        basis(view)
        record["view"] = view
    if notes is not None:
        record["notes"] = notes
    from .surface.briefs import NORMALS

    if accept and record.get("kind") in NORMALS and record.get("purpose") == "measurement":
        raise ValueError("Keep normal maps as structure. Fit them only with the surface tool.")
    if accept and record.get("purpose", "structure") == "measurement" and not confirm_camera:
        raise ValueError("Confirm the camera and crop before allowing numeric comparisons")
    record["camera_confirmed"] = bool(confirm_camera and accept)
    record["status"] = "accepted" if accept else "rejected"
    return _export(p, output, name, block=accept)
