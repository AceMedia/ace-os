"""Per-user touch target sizing for Ace's Tk applications."""
import os
from pathlib import Path
import tempfile
import tkinter as tk
from tkinter import ttk

from . import hardware_checks, pixel_keys


def preference():
    return Path.home() / ".config/ace-os/large-touch-controls"


def configure(root):
    root = root._root()
    if hasattr(root, "ace_large_touch"):
        return
    root.ace_original_scaling = float(root.tk.call("tk", "scaling"))
    root.ace_large_touch = preference().is_file()
    root.bind_all("<Map>", lambda event: size_widget(event.widget), add="+")
    apply(root)


def size_widget(widget):
    if not isinstance(widget, tk.Misc):
        return
    enabled = getattr(widget._root(), "ace_large_touch", False)
    if hasattr(widget, "ace_base_padding"):
        pixel_keys.set_padding(widget, *widget.ace_base_padding)
    elif isinstance(widget, (tk.Button, tk.Checkbutton, tk.Radiobutton)):
        if not hasattr(widget, "ace_normal_padding"):
            widget.ace_normal_padding = tuple(widget.winfo_pixels(widget.cget(key)) for key in ("padx", "pady"))
        x, y = widget.ace_normal_padding
        widget.configure(padx=max(x, 10) if enabled else x, pady=max(y, 9) if enabled else y)


def rows(root):
    style = ttk.Style(root)
    style.configure("TCheckbutton", padding=(10, 13) if root.ace_large_touch else (0, 3))
    if not hasattr(root, "ace_normal_rows"):
        root.ace_normal_rows = {name: int(style.lookup(name, "rowheight") or 20)
                                for name in ("Treeview", "AceFiles.Treeview")}
    for name, size in root.ace_normal_rows.items():
        style.configure(name, rowheight=max(36, size) if root.ace_large_touch else size)


def apply(root):
    root.tk.call("tk", "scaling", root.ace_original_scaling * (1.2 if root.ace_large_touch else 1))
    rows(root)
    def visit(w):
        size_widget(w)
        for child in w.winfo_children():
            visit(child)
    visit(root)


def save(root, enabled):
    path = preference()
    if enabled:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
            temp.write(b"1\n")
        os.replace(temp.name, path)
    else:
        path.unlink(missing_ok=True)
    root = root._root()
    configure(root)
    root.ace_large_touch = enabled
    apply(root)

def settings_controls(parent, frame):
    from tkinter import messagebox
    tk.Label(frame, text=hardware_checks.input_status(), anchor="w", justify="left",
             wraplength=500).pack(fill="x")
    large = tk.BooleanVar(value=getattr(parent._root(), "ace_large_touch", False))
    def resize():
        try:
            save(parent, large.get())
        except OSError as error:
            large.set(parent._root().ace_large_touch)
            messagebox.showerror("Touch controls", str(error), parent=frame)
    check = ttk.Checkbutton(frame, text="Use larger touch controls", variable=large, command=resize)
    check.pack(anchor="w")
    return check
