"""Exercise drive selection without opening any block devices."""
import runpy
from pathlib import Path
import sys
import tkinter as tk
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
tested = False


def fake_loop(root):
    global tested
    # Access the actual UI controls and call its handlers using a fake broker.
    import inspect
    scope = inspect.currentframe().f_back.f_globals
    root.update_idletasks()
    scope["root"].after = lambda *args: None
    buttons, fields = scope["buttons"], scope["fields"]
    update = scope["receive"]
    queue = scope["responses"]

    def reply(devices):
        import json
        queue.put(("devices", "", True, json.dumps({"blockdevices": devices})))
        update()

    def disk(path, filesystem, readonly=False):
        return dict(path=path, fstype=filesystem, ro=readonly, type="part", mountpoints=[],
                    label=path, size="64M")

    reply([])
    assert scope["status"].get().startswith("No compatible drives found")
    assert str(buttons["devices"]["state"]) == "normal"
    assert str(buttons["browse"]["state"]) == str(buttons["backup"]["state"]) == "disabled"
    reply([disk("/dev/fixture1", "BitLocker", True), disk("/dev/fixture2", "ext4")])
    fields["source"].current(0)
    scope["select_drive"](type("Event", (), {"widget": fields["source"]})())
    assert str(buttons["browse"]["state"]) == str(buttons["backup"]["state"]) == "disabled"
    assert str(buttons["check"]["state"]) == str(buttons["verify"]["state"]) == "normal"
    assert "locked by BitLocker" in scope["status"].get()
    reply([disk("/dev/fixture1", "ntfs", True), disk("/dev/fixture2", "ext4")])
    fields["source"].current(0)
    scope["select_drive"](type("Event", (), {"widget": fields["source"]})())
    assert str(buttons["browse"]["state"]) == str(buttons["backup"]["state"]) == "normal"
    root.destroy()
    tested = True


with patch.object(tk.Tk, "mainloop", fake_loop):
    runpy.run_path(str(Path(__file__).resolve().parents[1] / "recovery.py"))
assert tested
print("Recovery empty, locked, and actionable drive states passed.")

