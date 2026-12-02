"""Exercise the graphical installer against a private read-only disk-list fixture."""
import io
import json
import sys
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import installer


class DiskList:
    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def settimeout(self, _):
        pass

    def connect(self, path):
        assert path == "/run/ace-installer.sock"

    def sendall(self, request):
        assert json.loads(request)[0] == "disks"

    def makefile(self):
        return io.StringIO(json.dumps(["disks", [
            {"path": "/dev/vdb", "size": 24 * 1024**3, "serial": "ACE_TEST"}
        ]]) + "\n")


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


def check(root):
    width, height = root.winfo_screenwidth(), root.winfo_screenheight()
    root.geometry(f"{width}x{height}+0+0")
    root.update()
    widgets = list(descendants(root))
    picker = next(w for w in widgets if w.winfo_class() == "TCombobox")
    for _ in range(15):
        root.after(25)
        root.update()
        if picker.get():
            break
    assert "/dev/vdb" in picker.get(), picker.get()
    canvas = next(w for w in widgets if isinstance(w, tk.Canvas) and w.find_all()
                  and w.type(w.find_all()[0]) == "window")
    footer = root.grid_slaves(row=4, column=0)[0]
    buttons = footer.winfo_children()
    assert len(buttons) == 4
    def check_footer():
        for action in buttons:
            x, y = action.winfo_rootx(), action.winfo_rooty()
            assert action.winfo_ismapped() and action.winfo_height() >= 34
            assert 0 <= x < x + action.winfo_width() <= width
            assert 0 <= y < y + action.winfo_height() <= height

    check_footer()
    install = next(action for action in buttons if action["text"] == "Install")
    assert install.instate(["!disabled"])
    with patch.object(installer.dialog, "confirm", return_value=False) as confirm:
        install.invoke()
        confirm.assert_called_once()
        assert "/dev/vdb" in confirm.call_args.args[2]
    console = next(w for w in widgets if isinstance(w, tk.Radiobutton) and w["value"] == "console")
    full = next(w for w in widgets if isinstance(w, tk.Radiobutton) and w["value"] == "full")
    console.invoke()
    root.update()
    assert not any(w.winfo_ismapped() for w in widgets if isinstance(w, tk.Checkbutton))
    full.invoke()
    root.update()
    canvas.yview_moveto(1)
    root.update()
    assert canvas.yview()[1] >= .99, canvas.yview()
    for widget in widgets:
        if widget.winfo_ismapped() and isinstance(widget, (tk.Checkbutton, tk.Radiobutton, tk.Label)):
            assert widget.winfo_rootx() + widget.winfo_width() <= width, (widget, widget.cget("text"))
    check_footer()
    picker.focus_force()
    root.update()
    assert canvas.winfo_rooty() <= picker.winfo_rooty()
    assert picker.winfo_rooty() + picker.winfo_height() <= canvas.winfo_rooty() + canvas.winfo_height()
    print(f"Installer {width}x{height}: disk listing, profile switch, scroll, focus and visible actions passed")
    root.destroy()


with patch.object(installer.socket, "socket", side_effect=lambda *_: DiskList()), patch.object(tk.Tk, "mainloop", check):
    installer.main()
