"""Exercise the installed desktop apps on the disposable guest's X session."""
from pathlib import Path
import sys
import tempfile
import time
import tkinter as tk
from tkinter import ttk
from urllib.request import urlopen

sys.path.insert(0, "/opt/ace-os")
from desktop import accounts, appearance, capabilities, desktop_widgets, files, monitor, settings, store, theme

root = tk.Tk()
if sys.argv[1:] == ["accounts"]:
    theme.apply(root, "dark")
    root.title("Ace QA Accounts session")
    page = tk.Frame(root)
    page.pack(fill="both", expand=True)
    accounts.controls(root, page)
    root.mainloop()
    sys.exit(0)
root.withdraw()
root.ace_appearance = appearance.Appearance()
root.ace_widgets = desktop_widgets.DesktopWidgets(tk.Frame(root), root.ace_appearance)
window = None
screens = [(mode, app) for mode in ("dark", "light") for app in ("Files", "Settings", "Capabilities", "Monitor", "Store")]
samples = tempfile.TemporaryDirectory()
folder = Path(samples.name)
(folder / "Documents").mkdir()
(folder / "Sample.txt").write_text("Ace Files preview\n")
(folder / "Notes.txt").write_text("Ace Files filter\n")


def controls(parent, kind):
    for child in parent.winfo_children():
        if isinstance(child, kind):
            yield child
        yield from controls(child, kind)


def advance(_=None):
    global window
    if window:
        window.destroy()
    if not screens:
        root.destroy()
        return
    mode, app = screens.pop(0)
    theme.apply(root, mode)
    if app == "Files":
        files.open_files(root, folder)
        window = next(controls(root, tk.Toplevel))
        listing = next(controls(window, ttk.Treeview))
        field = list(controls(window, ttk.Entry))[-1]
        assert len(listing.get_children()) == 3
        field.insert(0, "sample")
        assert [listing.item(row, "text") for row in listing.get_children()] == ["Sample.txt"]
        field.delete(0, "end")
        assert len(listing.get_children()) == 3
    elif app == "Store":
        store.open_store(root)
        window = root._ace_store
        search = next(controls(window, ttk.Entry))
        search.insert(0, "blender")
        window.update_idletasks()
        labels = {widget["text"] for widget in controls(window, tk.Label) if widget.winfo_ismapped()}
        assert {"BUILT FOR ACE", "Blender"} <= labels and "VLC" not in labels, labels
        category = next(controls(window, ttk.Combobox))
        assert {"All apps", "Installed apps", "Games"} <= set(category["values"])
    elif app == "Monitor":
        window = theme.app_window(root)
        monitor.open_monitor(window)
        table = next(controls(window, ttk.Treeview))
        style = ttk.Style(table)
        assert style.lookup(table["style"], "fieldbackground") == theme.BG
        assert style.lookup(table["style"] + ".Heading", "foreground") == theme.INK
        assert next(controls(window, ttk.Checkbutton))["text"] == "Pause"
    else:
        if app == "Settings":
            settings.open_settings(root, True, "Display")
        else:
            capabilities.open_status(root)
        window = next(controls(root, tk.Toplevel))
        tabs = next(controls(window, ttk.Notebook))
        tabs.select(1 if app == "Capabilities" else 0)
        tabs.select(2 if app == "Capabilities" else 1)
        if app == "Capabilities":
            assert tabs.tab(tabs.select(), "text") == "SOFTWARE"
            tabs.select(1)
        else:
            assert tabs.tab(tabs.select(), "text") == "DISPLAY"
            assert next(controls(window.nametowidget(tabs.select()), ttk.Combobox)).get()
    window.geometry("880x510+140+90")
    window.bind("<F8>", advance)
    window.update_idletasks()
    window.lift()
    window.focus_force()
    root.update()
    assert window.winfo_viewable()
    if app == "Monitor":
        graph = next(controls(window, tk.Canvas))
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            root.update()
            if table.get_children() and graph.find_withtag("cpu"):
                break
            time.sleep(0.05)
        assert table.get_children(), "System Monitor did not show any processes"
        assert graph.find_withtag("cpu"), "System Monitor did not draw a CPU sample"
    if (app, mode) == ("Capabilities", "dark"):
        button = next(widget for widget in controls(window, ttk.Button)
                      if widget["text"] == "TEST VULKAN PRESENTATION")
        button.invoke()
        deadline = time.monotonic() + 20
        while button.instate(["disabled"]) and time.monotonic() < deadline:
            root.update()
            time.sleep(0.05)
        reports = [widget["text"] for widget in controls(window, tk.Label)]
        result = next((report for report in reports if report.startswith("Cube exited successfully")), "")
        assert "Software (CPU)" in result and "llvmpipe" in result.lower(), reports
        root.update()

    with urlopen(f"http://10.0.2.2:8088/ui-ready/{app.lower()}-{mode}", timeout=8):
        pass


advance()
root.mainloop()
