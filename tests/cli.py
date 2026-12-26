"""Exercise the ZIP only, including file paths with spaces, preview and failure cases."""

import hashlib
import json
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

package, source = map(lambda x: Path(x).resolve(), sys.argv[1:3])


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


with tempfile.TemporaryDirectory(dir=package.parent) as folder:
    root = Path(folder)
    with zipfile.ZipFile(package) as archive:
        assert archive.testzip() is None
        archive.extractall(root / "Astra Modeler")
    agent = root / "Astra Modeler" / "agent.py"

    def cmd(*args, expected=None):
        proc = subprocess.run(
            [sys.executable, str(agent), *map(str, args)],
            cwd=root,
            capture_output=True,
            encoding="utf-8",
            check=False,
        )
        if expected:
            assert proc.returncode != 0 and expected in proc.stderr, (proc.stdout, proc.stderr)
            return
        assert proc.returncode == 0, proc.stderr
        return json.loads(proc.stdout)

    radio = root / "ラジオ v1.blend"
    radio.write_bytes(source.read_bytes())
    original = digest(radio)
    cmd("observe", radio, "--size", 512, "-o", "views")
    hit = [
        "--source",
        "views",
        "--view",
        "front",
        "--at",
        310,
        321,
        "--mode",
        "object",
        "--expect",
        "Tuning",
    ]
    first = cmd("pick", radio, *hit, "-o", "pick")
    assert first["selection"]["selected"] == 5864
    edit = ["edit", radio, *hit, "--tool", "move", "--delta", 0.112, 0, 0.132]
    result = cmd(*edit, "-o", "preview")
    assert not result["saved"]
    saved = root / "revised.blend"
    cmd(*edit, "-o", "apply", "--save", saved)
    assert saved.is_file() and digest(radio) == original
    assert digest(root / "preview/comparison.png") == digest(root / "apply/comparison.png")
    cmd("pick", saved, *hit, "-o", "old", expected="Stale observation")
    cmd(*edit, "-o", "unexpected", "--save", radio, expected="new .blend file")
    assert digest(radio) == original and not (root / "unexpected").exists()
    print("Packaged CLI smoke test OK")
