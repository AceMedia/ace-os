"""Exercise kernel battery fixtures and selected widget sources on private X11."""
from pathlib import Path
import sys
import tempfile
import tkinter as tk
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop import battery, desktop_widgets

with tempfile.TemporaryDirectory() as temp:
    root_path = Path(temp)
    pack = root_path / "BAT0"
    pack.mkdir()
    for name, data in {"type":"Battery", "capacity":"53", "status":"Discharging",
                       "energy_full":"760", "energy_full_design":"1000",
                       "time_to_empty_now":"3670", "power_now":"-7150000"}.items():
        (pack / name).write_text(data)
    assert battery.read_batteries(root_path) == [("BAT0", 53, "Discharging", 76, 3670, 7.15)]
    (pack / "capacity").write_text("255")
    assert battery.read_batteries(root_path)[0][1] is None

root = tk.Tk()
canvas = tk.Canvas(root, width=640, height=480)
canvas.pack()
root.update()
anchor = tk.Button(root)
anchor.pack()
fixture = [("BAT0", 53, "Discharging", 76, 3670, 7.15)]
with patch.object(battery, "read_batteries", return_value=fixture), patch.object(tk.Menu, "tk_popup"):
    indicator = battery.Battery(root, anchor, None)
    indicator.style("#222222", "#dddddd", "#444444", "#999999", "#ffaa00", "")
    root.update()
    indicator.open()
    menu = root.ace_battery_menu
    menu.invoke(menu.index("end"))
    assert "About 1 h 1 min until empty" in root.clipboard_get()
    assert "Battery power 7.2 W" in root.clipboard_get()
record = dict(id="fixture", kind="Memory", style="Bar", x=0, y=0)
appearance = SimpleNamespace(values={"desktop_widgets":[record], "taskbar_edge":"bottom"})
with patch.object(desktop_widgets.DesktopWidgets, "read_memory", return_value=(.25, "Test")) as memory, \
     patch.object(desktop_widgets.DesktopWidgets, "read_cpu") as cpu, \
     patch.object(desktop_widgets.DesktopWidgets, "read_storage") as storage:
    widgets = desktop_widgets.DesktopWidgets(canvas, appearance)
    root.update()
    chart = widgets.cards["fixture"][-1]
    initial = chart.find_all()
    assert len(initial) == 2
    canvas.after_cancel(widgets.sample_timer)
    widgets.sample()
    root.update()
    assert chart.find_all() == initial
    assert memory.call_count == 2
    assert cpu.call_count == storage.call_count == 0
    assert widgets.sample_timer is not None
    appearance.values["desktop_widgets"] = []
    widgets.update()
    assert widgets.sample_timer is None
    appearance.values["desktop_widgets"] = [record]
    widgets.update()
    root.update()
    assert memory.call_count == 3
    assert widgets.sample_timer is not None
    canvas.pack_forget()
    root.update()
    assert widgets.sample_timer is None
    canvas.pack(fill="both", expand=True)
    root.update()
    assert memory.call_count == 4
    assert widgets.sample_timer is not None
root.destroy()
print("Battery telemetry and widget source and repaint checks passed.")

