from pathlib import Path
from threading import Event
import sys
import tkinter as tk
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop import panel, windows

root = tk.Tk()
root.geometry("640x120")
frame = tk.Frame(root)
frame.pack(fill="both", expand=True)
prefs = SimpleNamespace(values={"taskbar_pins": ["Ace Files"]})
context = Mock()
go, entered, finished = Event(), Event(), Event()
callbacks = []
watchers = []
focused = ['0x1']
root.report_callback_exception = lambda *args: callbacks.append(args)

def query():
    entered.set()
    if not go.wait(2):
        raise AssertionError("UI did not let the background query proceed")
    finished.set()
    return [("0x1", "Test window"), ("0x2", "Next window")], focused[0]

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
     patch.object(windows, "watch_root", side_effect=lambda _, __, callback: not watchers.append(callback)), \
     patch.object(windows, "window_icon", return_value=None):
    windows.taskbar(frame, context, prefs, tk.StringVar(root))
    wait_for(entered.is_set)
    assert not finished.is_set()
    go.set()
    def buttons():
        return {child["text"]: child for group in frame.winfo_children()
                for child in group.winfo_children() if isinstance(child, tk.Button)}
    wait_for(lambda: len(buttons()) == 3)
    before = buttons()
    colours = {name: item["bg"] for name, item in before.items()}
    focused[0] = "0x2"
    watchers[0]()
    wait_for(lambda: buttons()["Next window"]["bg"] == colours["Test window"])
    assert buttons() == before
    for label, shortcut in (("Next window", "<Shift-F10>"), ("Ace Files", "<Menu>")):
        button = buttons()[label]
        button.focus_force()
        root.update()
        button.event_generate(shortcut)
        root.update()
    assert context.call_args_list[0].args[1:] == ("0x2",)
    assert context.call_args_list[1].kwargs == {"pinned": "Ace Files"}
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


root = tk.Tk()
root.geometry("960x700")
bar = panel.build(root, lambda: None, None, root)
launcher = tk.Frame(root)
launcher.pack(fill="both", expand=True)
root.update()
assert not bar.pack_info()["expand"]
assert bar.winfo_height() == bar.winfo_reqheight()
assert launcher.winfo_height() > root.winfo_height() * 0.85
root.destroy()
print("The Lite taskbar leaves the remaining height to the launcher.")
