from datetime import date
from pathlib import Path
import sys
import tkinter as tk
from tkinter import ttk

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop import calendar_applet

root = tk.Tk()
calls = []
today = date.today()
calendar_applet.open_calendar(root, root, root, "left",
                             lambda anchor, edge, width, height: (calls.append(edge) or (10, 20)))
root.update()
popup = root.ace_calendar

def children(widget):
    for child in widget.winfo_children():
        yield child
        yield from children(child)

controls = list(children(popup))
buttons = {w["text"]: w for w in controls if isinstance(w, ttk.Button)}
title = next(w for w in controls if isinstance(w, tk.Label) and w["text"] == today.strftime("%B %Y"))
buttons["NEXT"].invoke()
assert title["text"] != today.strftime("%B %Y")
buttons["TODAY"].invoke()
assert title["text"] == today.strftime("%B %Y")
buttons["COPY TODAY'S DATE"].invoke()
assert root.clipboard_get() == today.isoformat()
assert calls == ["left"]
calendar_applet.open_calendar(root, root, root, "left", lambda *_: (10, 20))
assert not popup.winfo_exists()
root.destroy()
print("Taskbar calendar navigation, date clipboard and toggle passed.")

