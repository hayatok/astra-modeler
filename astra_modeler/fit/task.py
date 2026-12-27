# SPDX-License-Identifier: GPL-3.0-or-later
"""One child Blender per job. Publish only after successful exit and verified completion."""

import json
import os
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path

from ..spec import read

ACTIONS = frozenset(("fit", "fit-recheck", "fit-compare", "fit-guide", "turnaround", "probe"))


def atomic(path, data):
    tmp = path.with_suffix(".new")
    tmp.write_text(json.dumps(data, allow_nan=False), encoding="utf-8")
    os.replace(tmp, path)


def write_progress(root, fraction, label):
    """Publish a disposable UI update from the worker, never an input or a job result."""
    # A Windows reader can temporarily deny replacement of the previous file.
    # Retry briefly in the child only. A missed sample leaves the last good value
    # visible, and the next write reuses the private .new file.
    for delay in (0, 0.005, 0.015):
        if delay:
            time.sleep(delay)
        try:
            atomic(root / "progress.json", dict(fraction=fraction, label=label))
            return
        except OSError as exc:
            if getattr(exc, "winerror", None) not in (5, 32, 33):
                raise


class Task:
    def __init__(self, destination):
        self.out = Path(destination).absolute()
        if self.out.exists() or self.out.is_symlink():
            raise FileExistsError("Choose a new job output directory")
        self.out.parent.mkdir(parents=True, exist_ok=True)
        self.root = Path(tempfile.mkdtemp(prefix=".astra-fit-", dir=self.out.parent))
        self.process = None
        self._terminator = None
        self.stopping = None
        self.started = time.monotonic()
        self.fraction = 0.0
        self.label = "Starting Blender"
        self.closed = False

    def launch(self, blender, arguments, *, opencv=None, snapshot=False, module=False):
        if self.closed or self.process is not None or not arguments or arguments[0] not in ACTIONS:
            raise ValueError("Invalid Reference Fit job")
        exe = Path(blender)
        if not exe.is_absolute() or not exe.is_file():
            raise ValueError("Choose a full Blender installation for background work")
        request = self.root / "request.json"
        atomic(request, dict(arguments=[str(v) for v in arguments]))
        runner = str(Path(__file__).with_name("runner.py"))
        if module:
            # pip bpy runs without a Blender executable or GUI.
            command = [str(exe), "-I", runner, "--", str(request)]
        else:
            command = [
                str(exe),
                "--background",
                "--factory-startup",
                "--disable-autoexec",
                "--offline-mode",
                "--threads",
                str(max(1, min(8, (os.cpu_count() or 2) - 1))),
            ]
            if snapshot:
                command.append(str(self.root / "snapshot.blend"))
            command += ["--python-exit-code", "1", "--python", runner, "--", str(request)]
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.upper().startswith(("OPENAI_", "PYTHON", "ASTRA_", "BLENDER_USER_"))
        }
        cache = self.root / "temp"
        for key in ("CONFIG", "SCRIPTS", "EXTENSIONS"):
            path = self.root / key.lower()
            path.mkdir()
            env["BLENDER_USER_" + key] = str(path)
        cache.mkdir()
        env.update(TMPDIR=str(cache), TMP=str(cache), TEMP=str(cache))
        if opencv:
            env["ASTRA_FIT_PYTHON"] = str(opencv)
        options = (
            dict(creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW)
            if os.name == "nt"
            else dict(start_new_session=True)
        )
        with (self.root / "worker.log").open("wb") as log:
            self.process = subprocess.Popen(
                command, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, env=env, **options
            )

    def signal_tree(self, force):
        if self.process is None:
            return
        if os.name == "nt":
            if self.process.poll() is not None:
                return
            if self._terminator is not None:
                if self._terminator.poll() is not None or force:
                    self.process.kill()
                return
            system = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
            try:
                self._terminator = subprocess.Popen(
                    [str(system / "taskkill.exe"), "/pid", str(self.process.pid), "/T", "/F"],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
            except OSError:
                self.process.kill()
        else:
            try:
                os.killpg(self.process.pid, signal.SIGKILL if force else signal.SIGTERM)
            except ProcessLookupError:
                pass

    def cancel(self):
        if self.closed or self.stopping is not None:
            return
        self.stopping = time.monotonic()
        self.label = "Cancelling"
        self.signal_tree(False)

    def _update(self):
        try:
            msg = read(self.root / "progress.json")
            self.fraction = max(self.fraction, min(0.99, float(msg["fraction"])))
            self.label = str(msg["label"])[:125]
        except (OSError, KeyError, ValueError, TypeError):
            # Worker may not have started, or a progress file is being replaced.
            pass

    def poll(self):
        """Never wait for a running process in the UI. A completed result stays private until publish()."""
        if self.closed or self.process is None:
            raise RuntimeError("Job not started")
        if self.stopping is None:
            self._update()
        else:
            limit = 1.5 if self._terminator is not None else 0.45
            if time.monotonic() - self.stopping > limit:
                self.signal_tree(True)
            elif self._terminator is not None and self._terminator.poll() is not None:
                self.signal_tree(True)
        code = self.process.poll()
        if code is None:
            return None
        if self.stopping is not None:
            if self._terminator is not None and self._terminator.poll() is None:
                if time.monotonic() - self.stopping < 1.5:
                    return None
                self._terminator.kill()
            self.signal_tree(True)
            return dict(cancelled=True)
        if code or not (self.root / "done.json").is_file():
            self.signal_tree(True)
            path = self.root / "failure.json"
            if path.is_file():
                raise RuntimeError(read(path)["message"])
            with (self.root / "worker.log").open("rb") as f:
                f.seek(max(0, os.fstat(f.fileno()).st_size - 2400))
                lines = f.read().decode("utf8", errors="replace").strip().splitlines()
            raise RuntimeError(f"Background Blender exited ({code}) " + (lines[-1][:260] if lines else ""))
        return read(self.root / "done.json")

    def publish(self):
        folder = self.root / "result"
        if (
            self.closed
            or self.stopping is not None
            or self.process is None
            or self.process.poll() != 0
            or not (self.root / "done.json").is_file()
            or not folder.is_dir()
            or folder.is_symlink()
        ):
            raise ValueError("No finished Fit result to publish")
        if self.out.exists() or self.out.is_symlink():
            raise FileExistsError("Output appeared while working. Existing data retained.")
        os.rename(folder, self.out)

    def close(self):
        if self.closed:
            return
        if self.process is not None and self.process.poll() is None:
            self.signal_tree(False)
        # Synchronous shutdown is reserved for unload/exit. Normal cancellation
        # has already reaped both processes through the Blender event timer.
        if self._terminator is not None:
            try:
                self._terminator.wait(timeout=1.5)
            except subprocess.TimeoutExpired:
                self._terminator.kill()
                self._terminator.wait(timeout=1)
        if self.process is not None and self.process.poll() is None:
            self.signal_tree(True)
            self.process.wait(timeout=3)
        if self.stopping is not None and os.name != "nt":
            self.signal_tree(True)
        shutil.rmtree(self.root)
        self.closed = True
