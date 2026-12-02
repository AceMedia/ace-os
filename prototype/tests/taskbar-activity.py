from pathlib import Path
from threading import Event
import sys
import tkinter as tk
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop import windows

root = tk.Tk()
root.geometry("640x120")
frame = tk.Frame(root)
frame.pack(fill="both", expand=True)
prefs = SimpleNamespace(values={"taskbar_pins": []})
go, entered, finished = Event(), Event(), Event()
callbacks = []
root.report_callback_exception = lambda *args: callbacks.append(args)

def query():
    entered.set()
    if not go.wait(2):
        raise AssertionError("UI did not let the background query proceed")
    finished.set()
    return [("0x1", "Test window")], "0x1"

def wait_for(check, timeout=2200):
    result = tk.BooleanVar(root)
    remaining = timeout
    def tick():
        nonlocal remaining
        if check() or remaining <= 0:
            result.set(True)
        else:
            remaining -= 25
            root.after(25, tick)
    root.after_idle(tick)
    root.wait_variable(result)
    assert check(), callbacks

with patch.object(windows, "query_activity", side_effect=query), \
     patch.object(windows, "watch_root", return_value=False), \
     patch.object(windows, "window_icon", return_value=None):
    windows.taskbar(frame, lambda _: None, prefs, tk.StringVar(root))
    wait_for(entered.is_set)
    assert not finished.is_set()
    go.set()
    wait_for(lambda: any(isinstance(child, tk.Button) and child["text"] == "Test window"
                         for group in frame.winfo_children() for child in group.winfo_children()))
    frame.destroy()
    root.update()
    assert not callbacks
root.destroy()

with patch.object(windows.subprocess, "check_output", return_value=(
        "_NET_CLIENT_LIST = 0x1, 0x2\n_NET_ACTIVE_WINDOW = 0x2\n")) as call, \
     patch.object(windows, "query", return_value=[("0x2", "Current")]) as items:
    assert windows.query_activity() == ([("0x2", "Current")], "0x2")
    assert call.call_count == 1
    items.assert_called_once_with("0x1, 0x2")
print("Taskbar keeps processing Tk events during X queries and reads root state in one call.")

