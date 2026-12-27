# SPDX-License-Identifier: GPL-3.0-or-later
"""Run Reference Fit outside the interactive process, including on unsaved edits."""

import atexit
import sys
import time
import traceback
from dataclasses import dataclass
from pathlib import Path

import bpy
from bpy.app.handlers import persistent

from ..character.construct import KEY
from ..spec import fingerprint, read
from ..surface.stage import STAMP
from ..ui import new_folder
from . import pick, watch
from .backend import Backend
from .task import Task

PACKAGE = __package__.rsplit(".", 1)[0]
JOBS = ("turnaround", "probe", "author", "compare", "measure", "suggest", "plan", "recheck")
STUDIES = ("measure", "suggest", "plan")
_active = None
_watched = {}


def worker(context, name, *, stability=False):
    path = None
    if name == "opencv":
        addon = context.preferences.addons.get(PACKAGE)
        if addon:
            path = addon.preferences.fit_python
        if not path or path.startswith("//"):
            raise ValueError("Set an absolute OpenCV Python path in the Astra add-on preferences")
    return Backend(name, path, stability=stability)


def local(path):
    return Path(bpy.path.abspath(path)).absolute() if path else None


def review(settings):
    if not settings.folder or not settings.report_id:
        raise ValueError("Run a measurement first")
    path = local(settings.folder)
    data = read(path / "fit.json")
    if settings.report_id != data.get("id") or data["id"] != fingerprint(
        {k: v for k, v in data.items() if k != "id"}
    ):
        raise ValueError("The Fit report changed. Re-run the measurement.")
    return path, data


def form(scene, action, *, fixed=False):
    """Fast scene-local stale indicator. Validate the full guide and recipe again on transfer."""
    s = scene.astra_fit
    if action == "turnaround":
        turn = [
            action,
            s.turn_blank,
            s.turn_region,
            s.turn_size,
            s.turn_preset,
            s.turn_pitch,
            s.turn_span,
            s.turn_smooth,
        ]
        if not s.turn_blank:
            name = pick.name_of(scene)
            character = bpy.data.collections.get("Astra." + name)
            turn.extend(
                [
                    name,
                    scene.name,
                    scene.frame_current_final,
                    s.turn_check,
                    s.turn_locks,
                    character.get(KEY) if character else None,
                    s.turn_extra.name if s.turn_extra else None,
                ]
            )
        return fingerprint(turn)
    values = [action, s.backend]
    if action == "compare":
        values.extend([s.folder, s.report_id, s.previous])
    if action == "author":
        values.extend([s.project, s.lock, s.refs])
    if action in (*STUDIES, "recheck"):
        name = pick.name_of(scene)
        character = bpy.data.collections.get("Astra." + name)
        values.extend([name, s.project, s.guide, s.lock, s.corrections])
        values.append(character.get(KEY) if character else None)
        if any(
            v.startswith("//")
            for v in (s.project, s.guide, s.lock, s.corrections, s.plan, s.finish_base, s.study)
        ):
            values.append(bpy.data.filepath)
        if scene.get(STAMP):
            values.extend([scene.name, scene.frame_current, scene.frame_subframe])
        if action == "recheck":
            values.extend([s.finish_base, s.study])
        elif not fixed:
            values.extend([s.guide_key, pick.selection(s, validate=False)])
    if action in ("suggest", "plan"):
        values.extend(
            [
                s.stability,
                s.preserve,
                s.rounds if action == "suggest" else s.plan if action == "plan" else None,
            ]
        )
    if action == "suggest":
        values.extend([s.flow, s.shape, s.depth])
    return fingerprint(values)


def _identity(scene):
    return getattr(scene, "session_uid", None) or scene.as_pointer()


def _bind(scene, action):
    """Watch only explicitly selected files, never embedded paths in a saved report."""
    s = scene.astra_fit
    if action not in (*STUDIES, "author", "recheck"):
        return None
    if not s.project or (action != "author" and not s.guide):
        raise ValueError("Choose an Astra project and a guide, or start New guide.")
    paths = watch.sources(
        local(s.project),
        lock=local(s.lock),
        guide=local(s.guide) if action != "author" else None,
        refs=s.refs.split() if action == "author" else (),
        corrections=local(s.corrections) if action != "author" else None,
        plan=local(s.plan) if action == "plan" else None,
    )
    if action == "recheck":
        if s.study:
            paths.append(local(s.study) / "fit.json")
        if s.finish_base:
            folder = local(s.finish_base)
            if (folder / "recheck.json").is_file():
                paths += [folder / "recheck.json", folder / "recipe/fit.json", folder / "finished/fit.json"]
            else:
                paths.append(folder / "fit.json")
    return watch.Inputs(paths)


@dataclass
class _Tracked:
    path: str
    inputs: watch.Inputs
    fixed: str
    report: str
    change: str = ""


def reference_map(scene):
    """Return the latest baseline for this geometry. Changing the movable set leaves it valid."""
    s = scene.astra_fit
    for (owner, post), record in reversed(_watched.items()):
        if owner == _identity(scene) and record.path == (s.post if post else s.folder):
            if (
                record.fixed == form(scene, "measure", fixed=True)
                and not record.change
                and not record.inputs.difference()
            ):
                yield Path(record.path) / "finished" if post else Path(record.path), record.report


def _observe():
    """No disk IO from the draw handler. Watch jobs in open scenes only."""
    alive = {_identity(scene) for scene in bpy.data.scenes}
    refresh = False
    for key, record in list(_watched.items()):
        if key[0] not in alive:
            del _watched[key]
            continue
        if not record.change:
            record.change = record.inputs.difference()
            if record.change:
                refresh = True
    if refresh:
        _redraw()
    return 1.0 if _watched else None


def _remember(scene, job, report_id):
    if job.bound and job.action in (*STUDIES, "recheck"):
        key = (_identity(scene), job.action == "recheck")
        _watched.pop(key, None)
        _watched[key] = _Tracked(str(job.out), job.bound, form(scene, "measure", fixed=True), report_id)
        if not bpy.app.background and not bpy.app.timers.is_registered(_observe):
            bpy.app.timers.register(_observe, first_interval=1.0)


def stale(scene, *, post=False, verify=False):
    """Return an explanation or an empty string. Force full input checks for Studio."""
    s = scene.astra_fit
    action = "recheck" if post else s.report_action
    path = s.post if post else s.folder
    if not path or not action:
        return "No measurement"
    if (s.post_key if post else s.report_inputs) != form(scene, action):
        return "Earlier inputs or model"
    entry = _watched.get((_identity(scene), post))
    if not entry or entry.path != path:
        return "Earlier session"
    bound, difference = entry.inputs, entry.change
    if verify and not difference:
        difference = bound.difference(verify=True)
    return "Changed file: " + difference if difference else ""


def _snapshot(task, scene):
    members = {scene}
    if scene.get(STAMP):
        source = bpy.data.scenes.get(scene.get("source_scene", ""))
        if not source or source == scene:
            raise ValueError("Missing editable scene for this stage")
        members.add(source)
    path = task.root / "snapshot.blend"
    # A partial library write preserves the open file, undo, selection and unsaved edits.
    bpy.data.libraries.write(str(path), members, path_remap="ABSOLUTE", compress=False)
    return path


def _options(scene, action, task):
    s = scene.astra_fit
    if action == "turnaround":
        args = ["turnaround"]
        if s.turn_blank:
            args.append("--blank")
        else:
            args += [_snapshot(task, scene), "--name", pick.name_of(scene)]
            if scene.get(STAMP):
                args += ["--stage", scene.name]
            if s.turn_extra and (scene.get(STAMP) or not s.turn_check):
                args += ["--include-collection", s.turn_extra.name]
        if not s.turn_blank and s.turn_check and not scene.get(STAMP):
            if not s.turn_locks.strip():
                raise ValueError("Select hair locks to test eye clearance")
            args += ["--clearance", *s.turn_locks.split()]
        if s.turn_span:
            args += ["--span", str(s.turn_span)]
        return [
            *args,
            "--preset",
            s.turn_preset,
            "--region",
            s.turn_region,
            "--pitch",
            str(s.turn_pitch),
            "--size",
            str(s.turn_size),
            "--samples",
            "2" if s.turn_smooth and not s.turn_blank else "1",
        ]
    if action == "probe":
        return ["probe", s.backend]
    if action == "compare":
        path, _ = review(s)
        if not s.previous:
            raise ValueError("Choose an earlier Fit report folder")
        return ["fit-compare", local(s.previous), path]
    if not s.project:
        raise ValueError("Choose an Astra project")
    inputs = ["--project", local(s.project)]
    if s.lock:
        inputs += ["--lock", local(s.lock)]
    if action == "author":
        if not s.refs.split():
            raise ValueError("Enter at least one reference ID")
        return ["fit-guide", *inputs, "--refs", *s.refs.split()]
    if not s.guide:
        raise ValueError("Choose a Fit guide")
    stage = scene.get(STAMP)
    if action == "recheck" and not stage:
        raise ValueError("Use a finished Astra stage")
    if stage and action in ("suggest", "plan"):
        raise ValueError("Use the editable scene for proposals")
    inputs += ["--guide", local(s.guide), "--name", pick.name_of(scene)]
    if stage:
        inputs += ["--stage", scene.name]
    if s.corrections:
        inputs += ["--corrections", local(s.corrections)]
    if action == "recheck":
        command = "fit-recheck"
        if s.finish_base:
            inputs += ["--baseline", local(s.finish_base)]
        if s.study:
            inputs += ["--study", local(s.study)]
    else:
        command = "fit"
        chosen = pick.selection(s)
        if chosen:
            inputs += ["--locks", *chosen]
        if action == "plan":
            if not s.plan:
                raise ValueError("Select a Studio plan to test")
            inputs += ["--plan", local(s.plan)]
        if action == "suggest":
            inputs += ["--suggest", "--rounds", str(s.rounds)]
            if s.backend == "opencv":
                if sum((s.shape, s.flow, s.depth)) > 1:
                    raise ValueError("Choose one suggestion method")
                if s.depth:
                    inputs.append("--depth")
                elif s.shape:
                    inputs.append("--shape")
                elif s.flow:
                    inputs.append("--flow")
    args = [command, _snapshot(task, scene), *inputs]
    if action in ("plan", "suggest"):
        if s.stability and s.backend == "opencv":
            args.append("--stability")
        if not s.preserve:
            args.append("--allow-rig-change")
    return [*args, "--backend", s.backend]


def _finish(scene, task, result):
    action, out = task.action, task.out
    s = scene.astra_fit
    if result.get("cancelled"):
        s.status = "Cancelled • previous results kept"
        return
    if action == "probe":
        s.status = (
            "OpenCV " + result["opencv"] + " • NumPy " + result["worker_numpy"]
            if "opencv" in result
            else "Built-in OK"
        )
        return
    if action in STUDIES:
        report = read(task.root / "result/fit.json")
        if report["id"] != result["id"] or report["id"] != fingerprint(
            {k: v for k, v in report.items() if k != "id"}
        ):
            raise ValueError("Invalid background report")
        columns = pick.counts(report)
    if action == "recheck":
        report = read(task.root / "result/finished/fit.json")
        marks = pick.issues(report)
    task.publish()
    if task.key != form(scene, action) or (task.bound and task.bound.difference()):
        s.detached = str(out)
        s.status = "Inputs changed • snapshot saved separately, previous result kept"
        return
    if action in (*STUDIES, "recheck"):
        _remember(scene, task, report["id"])
        s.part_hint = report["part"]
    if action == "turnaround":
        s.turn_folder = str(out)
        s.turn_id = result["id"]
        s.turn_key = task.key
        s.turn_ready = bool(result.get("plan"))
        s.status = (
            "Open index.html to review the hair proposal"
            if s.turn_ready
            else "No eligible hair change. Open index.html for details"
            if result.get("clearance")
            else "Open index.html to compare viewing angles"
        )
    elif action == "compare":
        s.pair = str(out)
        s.status = "Open index.html in the comparison folder"
    elif action == "author":
        s.editor = str(out)
        s.status = "Open index.html and save your guide"
    elif action == "recheck":
        s.post = str(out)
        s.post_key = task.key
        s.post_marks = marks
        s.post_summary = " • ".join(result["warnings"][:3])
        if result.get("angle_checks"):
            n, issues = result["angle_checks"]
            s.post_summary += (" • " if s.post_summary else "") + f"Iris views: {issues}/{n} to review"
        s.status = (
            "Review finish • " + str(len(result["warnings"])) + " flags"
            if result["warnings"]
            else "Rechecked • no required flags"
        ) + " • snapshot"
    else:
        s.folder = str(out)
        s.report_id = result["id"]
        s.report_action = action
        s.report_inputs = task.key
        s.has_plan = bool(result["eligible"])
        s.columns = columns
        s.marks = pick.issues(report)
        s.pair = ""
        s.status = (
            result["blocked"][0]
            if result["blocked"]
            else "Measured snapshot • open index.html"
            if action == "measure"
            else str(len(result["eligible"])) + " eligible • open index.html"
        )


def active():
    return _active


def _owner(task):
    return next((s for s in bpy.data.scenes if _identity(s) == task.owner), None)


def _redraw():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                area.tag_redraw()


def tick():
    """Main-thread timer. Workers never call Blender APIs in another thread."""
    global _active
    task = _active
    if task is None:
        return None
    scene = _owner(task)
    running = False
    try:
        if scene is None:
            task.cancel()
        result = task.poll()
        if result is None:
            _redraw()
            running = True
            return 0.15
        if scene:
            _finish(scene, task, result)
    except Exception as exc:
        if scene:
            scene.astra_fit.status = "Fit failed • " + str(exc)
        if bpy.app.background:
            raise
        traceback.print_exc()
    finally:
        if not running:
            _active = None
            task.close()
            _redraw()
    return None


def start(context, action):
    global _active
    if _active is not None:
        raise ValueError("Finish or cancel the active Fit job first")
    if action not in JOBS or context.mode != "OBJECT":
        raise ValueError("Choose a Fit action in Object Mode")
    scene = context.scene
    s = scene.astra_fit
    python = (
        worker(context, s.backend).python if action not in ("author", "compare", "turnaround") else None
    )
    if action == "turnaround" and s.turn_check and not s.turn_blank and not scene.get(STAMP):
        python = worker(context, "opencv").python
    task = Task(new_folder(scene.astra, "fit-" + action))
    try:
        task.owner = _identity(scene)
        task.scene_name = scene.name
        task.action = action
        task.key = form(scene, action)
        task.bound = _bind(scene, action)
        args = _options(scene, action, task)
        module = bpy.app.background and not bpy.app.binary_path
        task.launch(
            sys.executable if module else bpy.app.binary_path,
            args,
            opencv=python,
            snapshot=action in (*STUDIES, "recheck") or (action == "turnaround" and not s.turn_blank),
            module=module,
        )
        _active = task
        s.status = "Started • " + action + " • snapshot"
        if bpy.app.background:
            # Headless scripts lack a window event loop. Use the same isolated job.
            while tick() is not None:
                time.sleep(0.1)
        else:
            bpy.app.timers.register(tick, first_interval=0.12)
    except BaseException:
        _active = None
        task.close()
        raise


def cancel():
    if _active is None:
        raise ValueError("No active Reference Fit job")
    _active.cancel()


def after_stage(context, original, destination):
    """Forward calibration, never per-character presets. Finish is independent of Fit success."""
    source = original.astra_fit
    if not source.guide or not source.project:
        return
    s = destination.astra_fit
    pick.copy_inputs(source, s)
    s.finish_base, s.study = source.finish_base, source.study
    if source.available:
        s.guide_key, s.available, s.move = source.guide_key, source.available, tuple(source.move)
    destination.astra.folder = original.astra.folder
    if source.after_finish:
        start(context, "recheck")


def _shutdown():
    global _active
    job, _active = _active, None
    if job:
        job.close()


@persistent
def reset(_=None):
    if bpy.app.timers.is_registered(tick):
        bpy.app.timers.unregister(tick)
    if bpy.app.timers.is_registered(_observe):
        bpy.app.timers.unregister(_observe)
    _watched.clear()
    _shutdown()
    pick.stop()


def install():
    bpy.app.handlers.load_pre.append(reset)
    atexit.register(_shutdown)


def uninstall():
    if reset in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(reset)
    atexit.unregister(_shutdown)
    reset()
