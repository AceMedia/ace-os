"""Exercise the graphical installer against a private installer-service fixture."""
from contextlib import contextmanager
from tkinter import ttk
import queue
import json
import sys
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import installer
from install_profiles import APPS


disk = {"path": "/dev/vdb", "size": 24 * 1024**3, "serial": "ACE_TEST"}
replies = queue.Queue()
requests = []


class FixtureService:
    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def settimeout(self, _):
        pass

    def connect(self, path):
        assert path == "/run/ace-installer.sock"

    def sendall(self, request):
        requests.append(json.loads(request))

    @contextmanager
    def makefile(self):
        def lines():
            while True:
                kind, payload = replies.get(timeout=5)
                yield json.dumps([kind, payload]) + "\n"
                if kind in {"disks", "error", "done"}:
                    return
        yield lines()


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
    name, _, detail = APPS["galculator"]
    calculator = next(w for w in widgets if isinstance(w, tk.Checkbutton) and w["text"].startswith(name))
    assert calculator["text"] in {name, f"{name}  ·  {detail}"}
    assert detail in calculator["text"] or any(
        isinstance(w, tk.Label) and w["text"] == detail for w in widgets)
    install = next(action for action in buttons if action["text"] == "INSTALL")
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
    steam = next(w for w in widgets if isinstance(w, tk.Checkbutton) and w["text"].startswith("Steam"))
    ge = next(w for w in widgets if isinstance(w, tk.Checkbutton) and w["text"].startswith("GE-Proton"))
    app_filter = next(w for w in widgets if isinstance(w, ttk.Combobox)
                      and "Recommended" in w["values"])
    iga = next(w for w in widgets if isinstance(w, tk.Checkbutton) and w["text"].startswith("IGA"))
    firefox = next(w for w in widgets if isinstance(w, tk.Checkbutton) and w["text"].startswith("Firefox ESR"))
    if root.getvar(iga["variable"]):
        iga.invoke()
    app_filter.set("Recommended")
    root.update()
    assert iga.winfo_ismapped() and not firefox.winfo_ismapped()
    app_filter.set("Compatible")
    root.update()
    firefox.invoke()
    app_filter.set("Recommended")
    root.update()
    assert not iga.winfo_ismapped() and not firefox.winfo_ismapped()
    app_filter.set("Compatible")
    root.update()
    firefox.invoke()
    assert ge["state"] == "disabled"
    steam.invoke()
    root.update()
    assert ge["state"] == "normal"
    assert any(isinstance(w, tk.Label) and w.winfo_ismapped()
               and "Linux-native games" in w.cget("text") for w in widgets)
    app_filter.set("Recommended")
    root.update()
    assert ge.winfo_ismapped()
    assert not root.getvar(ge["variable"])
    ge.invoke()
    app_filter.set("Compatible")
    steam.invoke()
    root.update()
    assert ge["state"] == "disabled" and not root.getvar(ge["variable"])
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
    refresh = next(action for action in buttons if action["text"] == "REFRESH")
    shutdown = next(action for action in buttons if action["text"] == "SHUT DOWN")
    progress = next(widget for widget in widgets if widget.winfo_class() == "TProgressbar")
    messages = [widget for widget in progress.master.winfo_children() if isinstance(widget, tk.Label)]

    def until(condition):
        for _ in range(80):
            root.after(10)
            root.update()
            if condition():
                return
        raise AssertionError("Installer did not reach the expected state")

    def shows(text):
        return any(widget.winfo_ismapped() and root.getvar(widget["textvariable"]) == text
                   for widget in messages)

    def start():
        with patch.object(installer.dialog, "confirm", return_value=True):
            install.invoke()
        until(lambda: requests[-1][0] == "install")
        assert requests[-1][1] == disk["path"]
        assert all(action.instate(["disabled"]) for action in buttons)

    start()
    replies.put(("stage", [3, 6, "Copying the Ace system"]))
    until(lambda: shows("Stage 3 of 6"))
    assert shows("Copying the Ace system") and progress.winfo_ismapped()
    assert progress["value"] == 2 and progress["maximum"] == 6
    check_footer()
    replies.put(("error", "Installation stopped during copying the Ace system (exit 1)."))
    until(lambda: refresh.instate(["!disabled"]))
    assert shows("Installation stopped during copying the Ace system (exit 1).")
    assert progress["value"] == 2 and shutdown.instate(["disabled"])
    assert not picker.get() and install.instate(["disabled"])

    refresh.invoke()
    replies.put(("disks", []))
    until(lambda: shows("No eligible installation drive found. Close mounted drives, then refresh."))
    assert not progress.winfo_ismapped() and picker.instate(["disabled"])
    refresh.invoke()
    replies.put(("disks", [disk]))
    until(lambda: install.instate(["!disabled"]))
    refresh.invoke()
    replies.put(("error", "Disk scan failed."))
    until(lambda: shows("Disk scan failed."))
    assert not picker.get() and not picker["values"] and install.instate(["disabled"])

    refresh.invoke()
    replies.put(("disks", [disk]))
    until(lambda: install.instate(["!disabled"]))
    start()
    replies.put(("stage", [6, 6, "Syncing files and verifying the partition table"]))
    until(lambda: progress["value"] == 5)
    assert shutdown.instate(["disabled"])
    replies.put(("done", "Ace AIO OS is installed."))
    until(lambda: shows("Installation complete"))
    assert progress["value"] == 6 and shutdown.instate(["!disabled"])
    assert not picker.get() and install.instate(["disabled"])
    check_footer()
    print(f"Installer {width}x{height}: layout, focus, stages, failure, empty and stale targets, completion passed")
    root.destroy()


real_is_file = Path.is_file
def fixture_file(path):
    if path.as_posix() in {"/run/live/medium/install/apps/galculator/Packages",
                     "/run/live/medium/install/steam-component",
                     "/run/live/medium/install/apps/iga/Packages",
                     "/run/live/medium/install/apps/firefox-esr/Packages"}:
        return True
    return real_is_file(path)


replies.put(("disks", [disk]))
with patch.object(Path, "is_file", fixture_file), \
        patch.object(installer.platform, "machine", return_value="x86_64"), \
        patch.object(installer.shutil, "which", return_value="/usr/games/steam"), \
        patch.object(installer.socket, "AF_UNIX", 1, create=True), \
        patch.object(installer.socket, "socket", side_effect=lambda *_: FixtureService()), \
        patch.object(tk.Tk, "mainloop", check):
    installer.main()
