"""Check installer stage reporting using a child process that only prints fixture data."""
import contextlib
import io
import json
import re
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import installer_backend as backend

script = Path(__file__).resolve().parents[2] / "scripts/install-to-vm-target.sh"
source = script.read_text()
stages = re.findall(r"^stage '([^']+)'$", source, flags=re.MULTILINE)
total = int(re.search(r"ACE_STAGE %d/(\d+)", source)[1])
assert len(stages) == total
disk = {"path": "/dev/vdb"}
popen = subprocess.Popen


def simulate(disks, last_stage, status):
    transcript = [f"ACE_STAGE {i}/{total} {label}" for i, label in enumerate(stages[:last_stage], 1)]
    transcript.append("fixture output")
    # The only child process started here is this Python printer.
    def child(command, **options):
        assert command == ["/bin/bash", "/opt/ace-os/install-to-vm-target.sh", disk["path"], "full"]
        return popen([sys.executable, "-c", "import sys; print(sys.argv[1]); sys.exit(int(sys.argv[2]))",
                      "\n".join(transcript), str(status)], **options)

    stream = io.StringIO()
    with patch.object(backend, "eligible_disks", return_value=disks), \
            patch.object(backend.subprocess, "Popen", side_effect=child) as proc, contextlib.redirect_stdout(stream):
        backend.install(disk["path"], "full", [])
    assert proc.call_count == bool(disks)
    return [json.loads(line) for line in stream.getvalue().splitlines()]


success = simulate([disk], total, 0)
assert success[0][0] == "progress" and success[-1][0] == "done"
assert [msg for msg in success if msg[0] == "stage"] == [
    ["stage", [i, total, label]] for i, label in enumerate(stages, 1)]
failed = simulate([disk], 3, 8)
assert failed[-1][0] == "error" and "copying the Ace system (exit 8)" in failed[-1][1]
assert "fixture output" in failed[-1][1] and not any(kind == "done" for kind, _ in failed)
assert simulate([], 0, 0)[-1] == ["error", "The selected disk is no longer an empty Ace VM target."]
print(f"{total} shell stages matched backend reports; success, child failure and stale target passed")
