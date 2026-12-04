"""Exercise filtering, copying, dismissal and live refresh in a private X display."""
from collections import deque
from pathlib import Path
import sys
import tkinter as tk
from tkinter import ttk
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop import notifications, theme

root = tk.Tk()
theme.apply(root, "dark")
root.ace_status = tk.StringVar(root)
notes = deque(["Wi-Fi connected", "Update available", "Backup finished"], maxlen=3)
prefs = SimpleNamespace(values={"taskbar_edge": "bottom"})
notifications.open_sidebar(root, root, prefs, notes, lambda *_: (0, 0))
root.update()
view = root.ace_notifications

def controls(widget):
    for child in widget.winfo_children():
        yield child
        yield from controls(child)

listing = next(w for w in controls(view) if isinstance(w, tk.Listbox))
entry = next(w for w in controls(view) if isinstance(w, ttk.Entry))
assert any(isinstance(w, ttk.Scrollbar) for w in controls(view))
style = ttk.Style(entry)
for mode in ("light", "dark"):
    theme.apply(root, mode)
    root.update()
    assert style.lookup("TEntry", "fieldbackground") == theme.PANEL
    assert style.lookup("TScrollbar", "troughcolor") == theme.BG
entry.insert(0, "upDate")
root.update()
assert listing.get(0, "end") == ("Update available",)
listing.selection_set(0)
listing.focus_force()
listing.event_generate("<Control-c>")
root.update()
assert root.clipboard_get() == "Update available"
listing.event_generate("<Delete>")
root.update()
assert list(notes) == ["Wi-Fi connected", "Backup finished"]
assert listing.get(0, "end") == ("No matching notifications.",)
entry.delete(0, "end")
listing.selection_set(1)
with patch.object(listing, "delete", wraps=listing.delete) as delete:
    notes.appendleft("New notification")
    for _ in range(5):
        root.ace_status.set("New notification")
    root.update()
    assert delete.call_count == 0
    assert listing.get(0, "end") == tuple(notes) and listing.curselection() == (2,)
    notes.appendleft("Another notification")
    root.ace_status.set("Another notification")
    root.update()
    assert listing.get(0, "end") == tuple(notes) and delete.call_count == 1
listing.selection_clear(0, "end")
listing.selection_set(2)
entry.insert(0, "wifi")
root.update()
assert not listing.curselection()
entry.delete(0, "end")
listing.selection_set(2)
entry.insert(0, "wi-fi")
root.update()
assert listing.get(0, "end") == ("Wi-Fi connected",)
assert listing.curselection() == (0,)
root.ace_status.set("Queued")
view.destroy()
root.update()
assert not root.ace_status.trace_info()
root.destroy()
print("Notification filter, copy and dismiss passed. A burst preserved the selected row.")

