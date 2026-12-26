# SPDX-License-Identifier: GPL-3.0-or-later
"""Bind each sidebar result to the local files it used. Never load paths from old reports."""

from pathlib import Path

from ..spec import Project, digest, read


def sources(project, *, guide=None, refs=(), lock=None, corrections=None, plan=None):
    """Include only the reference images and optional masks used by this job."""
    paths = [p for p in (project, guide, lock, corrections, plan) if p]
    selected = set(refs)
    if guide:
        targets = read(guide).get("targets")
        if not isinstance(targets, list) or len(targets) > 24:
            raise ValueError("Choose a valid Fit guide with up to 24 targets")
        local = Project(root=Path(guide).resolve().parent)
        for spec in targets:
            if not isinstance(spec, dict) or not isinstance(spec.get("ref"), str):
                raise ValueError("Missing reference in Fit target")
            selected.add(spec["ref"])
            source = spec.get("source")
            if isinstance(source, dict) and "mask" in source:
                paths.append(local.asset(dict(id="manual", image=source["mask"]), verify=False))
    if len(selected) > 8:
        raise ValueError("Select up to eight reference views")
    project_data = Project.load(project)
    for ref in project_data.refs:
        if ref["id"] in selected:
            for field in ("image", "mask"):
                if field in ref:
                    paths.append(project_data.asset(ref, field, verify=False))
    return paths


def _stat(path):
    st = path.stat()
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns


class Inputs:
    """Fast stat check for UI updates, content check before consuming a plan."""

    def __init__(self, paths):
        self.files = {}
        for path in dict.fromkeys(paths):
            info = _stat(path)
            if not path.is_file():
                raise ValueError("Expected a local input file")
            self.files[path] = (info, digest(path))
            if _stat(path) != info:
                raise ValueError("Input changed during setup. Re-run Fit.")

    def difference(self, *, verify=False):
        for path, (info, expected) in self.files.items():
            try:
                if _stat(path) != info or (verify and digest(path) != expected):
                    return path.name
            except OSError:
                return path.name
        return ""
