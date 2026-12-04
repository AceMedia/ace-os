"""Exercise drive selection without opening any block devices."""
import runpy
from pathlib import Path
import sys
import time
import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
tested = False


def descendants(parent):
    for child in parent.winfo_children():
        yield child
        yield from descendants(child)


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
    reply([disk("/dev/only-linux-drive", "ext4")])
    assert fields["source"].get() == ""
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
    queue.put(("browse", "/dev/fixture1", True,
               '"Photos/Family 2024.jpg"\n"Notes/Repairs.txt"'))
    update()
    assert scope["listing"].get(0, "end") == ("Photos/Family 2024.jpg", "Notes/Repairs.txt")
    scope["query"].set("PHOTOS 2024")
    assert scope["listing"].get(0, "end") == ("Photos/Family 2024.jpg",)
    assert scope["count"].get() == "1 of 2 files"
    scope["query"].set("unknown")
    assert scope["listing"].size() == 0
    scope["select_drive"](type("Event", (), {"widget": fields["source"]})())
    assert not scope["paths"]
    same_disk = dict(path="/dev/fixture", fstype=None, ro=False, type="disk", mountpoints=[],
                     children=[disk("/dev/fixture1", "ntfs", True), disk("/dev/fixture2", "ext4")])
    reply([same_disk])
    fields["source"].current(0)
    scope["select_drive"](type("Event", (), {"widget": fields["source"]})())
    assert str(buttons["backup"]["state"]) == "disabled"
    assert "separate physical drive" in scope["status"].get()
    queue.put(("devices", "", False, "Read failed. Choose Refresh to retry."))
    update()
    assert not fields["source"]["values"]
    assert str(buttons["browse"]["state"]) == str(buttons["verify"]["state"]) == "disabled"
    scope["system_checks"].invoke()
    diagnostics = next(widget for widget in root.winfo_children() if isinstance(widget, tk.Toplevel))
    panel = next(widget for widget in descendants(diagnostics) if isinstance(widget, tk.Text))
    deadline = time.monotonic() + 8
    report = ""
    while not report.strip() and time.monotonic() < deadline:
        root.update()
        report = panel.get("1.0", "end")
        time.sleep(.05)
    assert "Failed services" in report and "Detected drives" in report, report
    assert panel.cget("state") == "disabled"
    assert panel.cget("borderwidth") == 0
    assert len([widget for widget in descendants(diagnostics)
                if isinstance(widget, ttk.Scrollbar)]) == 2
    copy = next(widget for widget in descendants(diagnostics)
                if isinstance(widget, ttk.Button) and widget["text"] == "COPY REPORT")
    copy.invoke()
    assert diagnostics.clipboard_get() == panel.get("1.0", "end-1c")
    diagnostics.destroy()
    assert root.winfo_exists()
    desktop = scope["desktop"]
    scope["busy"] = True
    scope["update_actions"]()
    assert desktop.instate(["disabled"])
    scope["close_window"]()
    assert root.winfo_exists()
    reply([])
    assert desktop.instate(["!disabled"])
    scope["close_window"]()
    tested = True


with patch.object(tk.Tk, "mainloop", fake_loop):
    runpy.run_path(str(Path(__file__).resolve().parents[1] / "recovery.py"))
assert tested
print("Recovery empty, locked, and actionable drive states passed.")

