# SPDX-License-Identifier: GPL-3.0-or-later
"""Append-only, portable production notebook. No modeler, Blender or network calls here."""

import base64
import json
import os
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from ...observe import dump, fresh
from ...spec import digest, fingerprint, read
from .. import contour
from ..references import INVARIANTS, POLICY
from .methods import CARDS, cards_for, method, text
from .plan import (
    COMMON,
    EDIT_SECTIONS,
    FINISH_STUDIES,
    NEIGHBORS,
    SHOTS_AND_ARMS,
    STAGES,
    STUDIES,
    make_plan,
    recipe,
)

FORMAT = "astra-workflow-1"
MAX_PICTURES = 12


def _root(folder):
    path = Path(folder).expanduser()
    if path.is_symlink():
        raise ValueError("Use the actual project directory")
    return path.resolve()


def _input(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected a local file: {path.name}")
    return read(path)


def picture(path, *, view=None, label=None, **metadata):
    return dict(file=path.name, sha256=digest(path), view=view, label=label or path.stem, **metadata)


def _copy_image(folder, src, stem, view=None):
    src = Path(src)
    if not src.is_file() or src.is_symlink() or src.stat().st_size > 64 * 1024**2:
        raise ValueError("Choose a local PNG or JPEG, up to 64 MiB")
    data = src.read_bytes()
    if data.startswith(b"\x89PNG\r\n\x1a\n") and data[12:16] == b"IHDR":
        suffix = ".png"
    elif data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9"):
        suffix = ".jpg"
    else:
        raise ValueError("Evidence must be a PNG or JPEG")
    dest = folder / (stem + suffix)
    dest.write_bytes(data)
    return picture(dest, view=view, label=src.name[:120], origin="external")


def _safe_file(entry, descriptor):
    name = descriptor["file"]
    if (
        not isinstance(name, str)
        or Path(name).name != name
        or not name.isascii()
        or not name.endswith((".png", ".jpg"))
        or not name.replace("-", "").replace("_", "").replace(".", "").isalnum()
    ):
        raise ValueError("Invalid evidence name")
    path = entry / name
    if path.is_symlink() or not path.is_file():
        raise ValueError("Missing local evidence: " + name)
    return path


def _proof(state, event):
    for image in event.get("images", []):
        state["proof"].append(dict(image, revision=event["revision"]))


def _move(s, event):
    q = s["queue"]
    step = q[0]
    kind = event["kind"]
    if step != event["step"]:
        raise ValueError("Broken workflow history: unexpected stage")
    if kind == "method":
        _register(s["cards"], event["card"])
        return
    if kind == "inspect":
        if s["waiting"]:
            raise ValueError("Resolve the reference request first")
        _proof(s, event)
        return
    if kind != "decision":
        raise ValueError("Unexpected workflow event")
    choice = event["choice"]
    if choice not in choices(s):
        raise ValueError(f"Unknown outcome {choice} at {step}")
    if event.get("adopted"):
        s["adopted"] = event["adopted"]
    if event.get("change"):
        s["dirty"].add(step)
    if choice == "reference":
        s["waiting"] = True
    elif choice in ("supplied", "infer"):
        s["waiting"] = False
    elif choice == "accept":
        q.pop(0)
        s["accepted"][step] = event["revision"]
        if step in s["dirty"]:
            if not event.get("adopted"):
                # An artist can approve a hand edit with external screenshots.
                # Don't point the next worker at a previously adopted file.
                s["adopted"] = None
            s["dirty"].remove(step)
            for neighbor in NEIGHBORS.get(step, ()):
                if neighbor in s["accepted"]:
                    del s["accepted"][neighbor]
                    q.insert(q.index("impression"), neighbor)
    elif choice != "retry":
        dest = STAGES[step]["routes"][choice]["target"]
        if dest != step:
            if dest in q:
                q.remove(dest)
            s["accepted"].pop(dest, None)
            q.insert(0, dest)
            if step == "delivery" and "impression" not in q:
                s["accepted"].pop("impression", None)
                q.insert(1, "impression")
    s["proof"] = []
    s["last"] = {k: event[k] for k in ("revision", "step", "choice", "note", "actor", "change")}
    if event.get("review"):
        s["last_review"] = dict(event["review"], revision=event["revision"], step=step)


def _register(cards, data):
    card = method(data)
    if len(cards) >= 64 or any(c["id"] == card["id"] for c in cards_for(card["stage"], cards)):
        raise ValueError("Choose a distinct technique ID. Up to 64 project techniques.")
    cards.append(card)


def _load(root):
    project = _input(root / "workflow.json")
    if project.get("format") != FORMAT:
        raise ValueError("Select an Astra workflow folder")
    plan = recipe(project["plan"])
    for k in ("goal", "keep"):
        text(project[k], k)
    s = dict(
        project=project,
        plan=plan,
        cards=[],
        revision=0,
        queue=plan["stages"].copy(),
        accepted={},
        adopted=None,
        dirty=set(),
        waiting=False,
        proof=[],
        last=None,
        events=[],
        last_review=None,
    )
    for card in project["cards"]:
        _register(s["cards"], card)
    if project.get("reference"):
        _safe_file(root, project["reference"])
    previous = fingerprint(project)
    # Read numbered directories in order. Temporary folders left by interrupted
    # renders aren't decisions. A missing committed step must not silently rewind.
    for n, folder in enumerate(
        sorted(p for p in root.iterdir() if len(p.name) == 6 and p.name.isdigit()), 1
    ):
        if folder.name != f"{n:06d}" or folder.is_symlink():
            raise ValueError(f"Missing or linked event {n}")
        entry = _input(folder / "event.json")
        if not s["queue"] or entry.get("revision") != n or entry.get("previous") != previous:
            raise ValueError(f"Event {n} does not match the previous revision")
        for img in entry.get("images", []):
            _safe_file(folder, img)
        _move(s, entry)
        s["events"].append(entry)
        s["revision"] = n
        previous = fingerprint(entry)
    s["previous"] = previous
    return s


def choices(s):
    if not s["queue"]:
        return {}
    if s["waiting"]:
        return {"supplied": "補足画像を記録して再開", "infer": "仮説と限界を明記して再開"}
    return {
        **COMMON,
        **{
            k: f"{v['when']} → {STAGES[v['target']]['title']}"
            for k, v in STAGES[s["queue"][0]]["routes"].items()
        },
    }


def active(folder, step=None, revision=None, *, allow_waiting=False):
    s = _load(_root(folder))
    if not s["queue"]:
        raise ValueError("This workflow is complete. Start another one for a new revision.")
    if (revision is not None and revision != s["revision"]) or (step and step != s["queue"][0]):
        raise ValueError(
            f"Stale decision. Current step {s['queue'][0]}, revision {s['revision']}. Read status."
        )
    if s["waiting"] and not allow_waiting:
        raise ValueError("Record supplied with a reference or infer with a stated assumption")
    return s


def technique(state, name):
    step = state["queue"][0]
    for card in cards_for(step, state["cards"]):
        if name == card["id"]:
            return card
    raise ValueError("Choose a technique attached to this stage. Read workflow status.")


def _image_summary(image, revision):
    path = f"{revision:06d}/{image['file']}"
    return dict(
        revision=revision,
        path=path,
        **{k: image[k] for k in ("view", "label", "pose", "mode") if image.get(k)},
    )


# One discriminating reference per question. Text in a card or note stays
# separate from the fixed brief, including when the study is user-supplied.
REFERENCE_BY_STUDY = {
    ("face", "planes"): ("頬と顎", "前髪を避け、目の高さから頬・口角・顎のつながる側面を一枚。"),
    ("face", "acting"): (
        "まぶた",
        "口元と視線は同じまま、目を半分だけ閉じた斜め顔。まつ毛と頬の境を見せる。",
    ),
    ("hair", "parting"): (
        "分け目",
        "頭頂寄りから髪型単体を一枚。分け目、耳の位置、生え際から最初に曲がる所を見せる。",
    ),
    ("hair", "strand"): (
        "前髪の奥行き",
        "額から眉にかかる毛束の横顔を一枚。額との距離と先端の位置を見せる。",
    ),
    ("body", "leg_form"): (
        "膝とふくらはぎ",
        "横から腿・膝・足首を含む立ち姿の設定画。靴底と膝の位置を保つ。",
    ),
    ("body", "palm"): ("掌", "指の長さと親指の付け根を保ち、手の甲と掌の厚みが分かる斜めの手元。"),
    ("body", "shift"): (
        "骨盤と支持脚",
        "片脚に体重を移した原画なら、胴体から足までを同じ斜めの角度で見せる。",
    ),
    ("clothing", "seam"): (
        "服の取り付け",
        "装飾を含む衣装単体の斜め図。袖付けや縁取りの位置と、どの布につくかを見せる。",
    ),
    ("shading", "clay"): (
        "陰影の面",
        "顔・髪の同じ角度で地色が読み取れる柔らかな光の資料。陰影の境界を強調しない。",
    ),
    ("rig", "reach"): ("手先と肩", "腕を水平にした姿勢で、肩から指先まで切れない正面図。"),
}


def _reference(s, step, spec):
    event = next(e for e in reversed(s["events"]) if e.get("choice") == "reference")
    inspected = [s["events"][i - 1] for i in event.get("used", [])]
    recent = inspected[-1]["study"] if inspected else {}
    method_id = event.get("method") or (inspected[-1].get("method") if inspected else None)
    test = technique(s, method_id)["study"] if method_id else recent.get("test")
    if not test:
        test = s["plan"].get("studies", {}).get(step, spec["studies"][0])
    title, brief = REFERENCE_BY_STUDY.get((step, test), (spec["title"], spec["reference"]))
    actual = step == "delivery"
    return dict(
        study=test,
        method=method_id,
        subject=title,
        brief=brief
        if actual
        else (
            INVARIANTS
            if test not in {"acting", "reach"}
            else "同じ人物の設定画を基準に体格、顔立ち、配色、左右の向きを保つ。"
        )
        + brief,
        reason=event["note"],
        policy="Supply a real screenshot from the destination. Never generate a substitute."
        if actual
        else POLICY,
        kind="destination_screenshot" if actual else "design_reference",
        checked=[dict(revision=e["revision"], views=e["study"]["views"]) for e in inspected],
        lock=recent.get("lock"),
        piece=recent.get("piece"),
    )


def _task(item):
    """Keep the handoff tied to the chosen study. Never silently pick an imported card."""
    step = item["step"]
    observations = item["observations"]
    recent = observations[-1] if observations else {}
    request = item.get("reference_request")
    if request:
        origin, test, chosen = "reference", request["study"], request.get("method")
    elif recent:
        origin, test, chosen = "inspection", recent["test"], recent.get("method")
    else:
        origin, test, chosen = "plan", item["study"]["id"], None
    if chosen:
        card = next((c for c in item["methods"] if c["id"] == chosen), None)
    else:
        card = next((c for c in CARDS if c["stage"] == step and c["study"] == test), None)
    task = dict(origin=origin, study=test, method=None)
    if card:
        task.update(
            method=card["id"],
            title=card["title"],
            when=card["when"],
            steps=card["steps"],
            protect=card["protect"],
            avoid=card["avoid"],
        )
    if recent:
        task["revision"] = recent["revision"]
    for part in ("piece", "lock"):
        if key := (request or recent).get(part):
            task[part] = key
    if step in EDIT_SECTIONS:
        task["edit_section"] = EDIT_SECTIONS[step]
        task["repeatable"] = [e["revision"] for e in observations if e["source"].get("sha256")]
    if step in contour.LIMITS:
        task.update(
            regions=contour.FACE if step == "face" else contour.BODY,
            mm_limit=contour.LIMITS[step],
            sides=["both", "L", "R"],
        )
    if step == "hair":
        task["bend"] = "Use one named lock. Fix root and tip. Inspect profile and the held projection."
    if step == "clothing":
        task["isolate"] = "Read garments.base_triangles in event.json and give seam one --piece pattern."
    return task


def _view(s, history=False):
    q = s["queue"]
    step = q[0] if q else None
    level = (
        "complete"
        if not step
        else "awaiting_reference"
        if s["waiting"]
        else ("visual_pending" if s["proof"] else "working")
    )
    p = s["project"]
    item = dict(
        format=FORMAT,
        revision=s["revision"],
        status=level,
        goal=p["goal"],
        keep=p["keep"],
        reference=p.get("reference"),
        holdout=s["plan"]["holdout"],
        step=step,
        queue=q,
        approved=s["accepted"],
        last_decision=s["last"],
        last_technical_review=s["last_review"],
        evidence=[_image_summary(i, i["revision"]) for i in s["proof"]],
        observations=[
            dict(
                revision=e["revision"],
                test=e["study"]["test"],
                method=e.get("method"),
                piece=e["study"].get("piece"),
                lock=e["study"].get("lock"),
                source=e["source"],
                baseline=e.get("baseline"),
                edit=e.get("edit"),
                details=f"{e['revision']:06d}/event.json",
            )
            for e in s["events"]
            if e["revision"] in {img["revision"] for img in s["proof"]}
        ],
        references=[
            dict(
                step=e["step"],
                decision=e["choice"],
                note=e["note"],
                images=[_image_summary(i, e["revision"]) for i in e["images"]],
            )
            for e in s["events"]
            if e.get("choice") in ("supplied", "infer")
        ],
        board="index.html",
        choices=choices(s),
        adopted=s["adopted"],
    )
    if step:
        spec = STAGES[step]
        item.update(stage=spec, methods=cards_for(step, s["cards"]))
        if s["waiting"]:
            item["reference_request"] = _reference(s, step, spec)
        else:
            test = s["plan"].get("studies", {}).get(step, spec["studies"][0])
            item["study"] = dict(id=test, **STUDIES[test])
            if (
                test in FINISH_STUDIES
                and step in ("impression", "delivery")
                and item["holdout"] not in item["study"]["views"]
            ):
                item["study"]["views"] = [*item["study"]["views"], item["holdout"]]
            item["next"] = (
                "Compare the actual images. Record an observed decision."
                if s["proof"]
                else ("Inspect the saved scene or supply existing visual evidence.")
            )
        item["task"] = _task(item)
    if history:
        item["history"] = s["events"]
    return item


def status(folder, *, history=False, html=None):
    root = _root(folder)
    state = _load(root)
    data = _view(state, history)
    if html is not None:
        output = Path(html)
        if output.suffix.lower() != ".html" or output.is_symlink():
            raise ValueError("Choose a new local .html file")
        content = _page(state, _view(state), root)
        with output.open("x", encoding="utf-8") as fp:
            fp.write(content)
        data["export"] = str(output)
    return data


def _write(path, value):
    # Only replace derived views. The immutable event directories are authoritative.
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as f:
        f.write(value)
    try:
        os.replace(f.name, path)
    finally:
        Path(f.name).unlink(missing_ok=True)


def _embed(s, root):
    # Only explicit exports include image bytes. Do not crawl unrelated files,
    # follow links or embed binary scenes, edit scripts, or private absolute paths.
    assets = {}
    total = 0
    refs = [(None, s["project"]["reference"])] if s["project"].get("reference") else []
    for e in s["events"]:
        refs.extend((e["revision"], image) for image in e.get("images", []))
    for revision, image in refs:
        folder = root if revision is None else root / f"{revision:06d}"
        path = _safe_file(folder, image)
        total += path.stat().st_size
        if total > 128 * 1024**2:
            raise ValueError("Standalone export is limited to 128 MiB of images. Open index.html locally.")
        if digest(path) != image["sha256"]:
            raise ValueError("Image changed: " + path.name)
        mime = "image/png" if path.suffix == ".png" else "image/jpeg"
        assets[path.relative_to(root).as_posix()] = f"data:{mime};base64," + base64.b64encode(
            path.read_bytes()
        ).decode("ascii")
    return assets


def _page(s, data, embed_root=None):
    used = {(e["step"], e.get("method")) for e in s["events"] if e.get("method")}
    board = dict(
        data,
        events=s["events"],
        titles={k: v["title"] for k, v in STAGES.items()},
        used_methods=[c for step in STAGES for c in cards_for(step, s["cards"]) if (step, c["id"]) in used],
    )
    if embed_root:
        board["assets"] = _embed(s, embed_root)
    template = Path(__file__).with_name("board.html").read_text(encoding="utf-8")
    content = json.dumps(board, ensure_ascii=True, allow_nan=False).replace("<", "\\u003c")
    return template.replace("__ASTRA_WORKFLOW__", content)


def _publish(root):
    s = _load(root)
    data = _view(s)
    _write(root / "index.html", _page(s, data))
    _write(root / "next.json", json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2) + "\n")
    return data


def start(folder, *, goal, keep, focus=None, holdout=None, reference=None, plan=None, cards=None):
    root = _root(folder)
    if plan and (focus or holdout):
        raise ValueError("A plan includes its own stages and holdout angle")
    definition = recipe(_input(Path(plan))) if plan else make_plan(focus, holdout or "reverse")
    techniques = []
    for card in cards or ():
        _register(techniques, _input(Path(card)))
    project = dict(
        format=FORMAT, goal=text(goal, "goal"), keep=text(keep, "keep"), plan=definition, cards=techniques
    )
    with fresh(root) as dest:
        if reference:
            project["reference"] = _copy_image(dest, reference, "original")
        dump(dest / "workflow.json", project)
        dump(dest / "plan.json", definition)
        state = _publish(dest)
    return state


@contextmanager
def append(folder, state, kind, **fields):
    root = _root(folder)
    n = state["revision"] + 1
    if n > 999999:
        raise ValueError("Start a fresh workflow")
    entry = dict(
        revision=n,
        previous=state["previous"],
        kind=kind,
        step=state["queue"][0],
        created=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        images=[],
        **fields,
    )
    path = root / f"{n:06d}"
    if path.is_symlink():
        raise ValueError("Unexpected linked revision directory")
    with fresh(path) as temporary:
        yield temporary, entry
        before = _load(root)
        if before["previous"] != state["previous"]:
            raise ValueError("Another editor recorded a revision. Read workflow status before retrying.")
        _move(before, entry)
        dump(temporary / "event.json", entry)
    _publish(root)


def add(folder, card, *, revision=None):
    state = active(folder, revision=revision, allow_waiting=True)
    with append(folder, state, "method", card=_input(Path(card))):
        pass
    return status(folder)


def baseline(state, revision):
    if type(revision) is not int or revision < 1 or revision > state["revision"]:
        raise ValueError("Specify an existing inspection revision")
    event = state["events"][revision - 1]
    if event["kind"] != "inspect" or event["step"] != state["queue"][0]:
        raise ValueError("Select an inspection of this step")
    return event


def for_pixel(folder, source, label, points):
    """Resolve the path against the recorded list, never the user's filesystem path."""
    if not source.is_file() or source.suffix.lower() != ".blend":
        raise ValueError("Use the saved .blend captured for this inspection")
    root = _root(folder)
    state = _load(root)
    for entry in state["events"]:
        if entry["kind"] != "inspect":
            continue
        for image in entry["images"]:
            if label != f"{entry['revision']:06d}/{image['file']}":
                continue
            if not image.get("source") or image["source"] != digest(source):
                raise ValueError(
                    "Use the exact saved file from the inspection. Live shots cannot be reconstructed."
                )
            if digest(_safe_file(root / f"{entry['revision']:06d}", image)) != image["sha256"]:
                raise ValueError("The inspection image has changed")
            camera = entry["cameras"][image["projection"]]
            if fingerprint(camera) != image["projection"]:
                raise ValueError("Camera data changed")
            width, height = camera["size"]
            if not 1 <= len(points) <= 32 or any(
                not (0 <= x < width and 0 <= y < height) for x, y in points
            ):
                raise ValueError(f"Supply 1–32 pixels within {width} × {height}, starting at 0, 0")
            return entry, image
    raise ValueError(
        "Choose a matching inspection path from workflow status, including its revision folder"
    )


def _technical(directory):
    path = _root(directory) / "handoff.json"
    doc = _input(path)
    if doc.get("format") != "astra-atelier-review-1" or not isinstance(doc.get("status"), dict):
        raise ValueError("Use an atelier review directory containing handoff.json")
    status = doc["status"]
    return dict(
        name=doc["name"],
        sha256=digest(path),
        technical=status["technical"],
        errors=status["error_count"],
        warnings=status["review_count"],
        passed=doc["integrity"]["passed"] is True,
        mode=doc.get("mode"),
        recipe_id=doc.get("pin_input", {}).get("recipe_id"),
        source=doc.get("scene_sha256"),
    )


def record(
    folder,
    *,
    step,
    choice,
    note,
    evidence=None,
    seen=None,
    change=None,
    actor="agent",
    review=None,
    revision=None,
    method=None,
    select=None,
):
    state = active(folder, step, revision, allow_waiting=True)
    allowed = choices(state)
    if choice not in allowed:
        raise ValueError("Choose an outcome from " + ", ".join(allowed))
    if method is not None:
        technique(state, method)
    evidence = list(evidence or [])
    if len(evidence) > MAX_PICTURES or (
        seen and (len(seen) != len(evidence) or any(v not in SHOTS_AND_ARMS for v in seen))
    ):
        raise ValueError("Supply up to 12 images and one valid --seen view per image")
    if choice == "supplied" and not evidence:
        raise ValueError(
            "Attach the additional reference with --evidence. Use infer to document an assumption."
        )
    technical = _technical(review) if review else None
    proof = state["proof"]
    adopted = None
    inspected = sorted({i["revision"] for i in proof})
    if select is not None and (choice != "accept" or select not in inspected):
        raise ValueError("Select a reviewed inspection from the current step when accepting")
    if choice == "accept" and inspected:
        if select is None and len({i.get("source") or i["revision"] for i in proof}) > 1:
            raise ValueError("Choose a candidate with --select from " + str(inspected))
        selected = baseline(state, select if select is not None else inspected[-1])
        n = selected["revision"]
        adopted = dict(revision=n, **selected["source"])
        if method is None:
            method = selected.get("method")
        edited = next(
            (
                e
                for e in reversed(state["events"])
                if e.get("edit") and e["source"].get("sha256") == adopted.get("sha256")
            ),
            None,
        )
        if edited:
            model = _root(folder) / f"{edited['revision']:06d}" / "model.blend"
            if model.is_symlink() or digest(model) != adopted["sha256"]:
                raise ValueError("The local candidate changed. Inspect it again.")
            adopted["model"] = f"{edited['revision']:06d}/model.blend"
            if edited["revision"] in inspected:
                change = change or edited["edit"]["id"]
    if choice == "accept":
        if not evidence and not proof:
            raise ValueError("Review images before accepting. Run inspect or attach --evidence.")
        target = adopted or state["adopted"] or {}
        chosen = target.get("sha256")
        if (
            step in ("impression", "delivery")
            and chosen
            and (state["adopted"] or {}).get("sha256") not in (None, chosen)
        ):
            raise ValueError(
                "The saved model changed. Revisit its part and approve it before final review."
            )
        if step == "impression" and state["plan"]["holdout"] not in [
            i["view"] for i in proof if i.get("source") == chosen
        ] + list(seen or []):
            raise ValueError(
                "Review the reserved angle with inspect or supply external evidence and --seen"
            )
        if step == "delivery":
            if (
                not technical
                or technical["technical"] != "passed"
                or not technical["passed"]
                or technical["errors"] != 0
            ):
                raise ValueError("Delivery requires --review from the current successful atelier audit")
            if not evidence:
                raise ValueError("Attach a screenshot from the actual destination with --evidence")
            if chosen and technical.get("source") != chosen:
                raise ValueError("Repeat the technical review on the adopted Blender file")
            if (
                not chosen
                and target.get("recipe_id")
                and technical.get("recipe_id")
                and target["recipe_id"] != technical["recipe_id"]
            ):
                raise ValueError("Inspection and technical review used different recipes")
        for img in proof:
            path = _safe_file(_root(folder) / f"{img['revision']:06d}", img)
            if digest(path) != img["sha256"]:
                raise ValueError("An inspection image changed. Restore it or retry the step.")
    if change is not None and step in ("impression", "delivery"):
        raise ValueError("Route back to the part that changed before recording a new edit")
    fields = dict(
        choice=choice,
        note=text(note, "note"),
        change=text(change, "change") if change is not None else None,
        actor=text(actor, "actor", 80),
        method=method,
        review=technical,
        used=inspected,
        adopted=adopted,
    )
    with append(folder, state, "decision", **fields) as (dest, event):
        for i, src in enumerate(evidence):
            event["images"].append(_copy_image(dest, src, f"provided-{i + 1}", seen[i] if seen else None))
    return status(folder)
