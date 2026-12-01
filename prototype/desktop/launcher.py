from pathlib import Path
import shutil
import subprocess
import tkinter as tk
from . import theme as t
from .catalogue import APPS as STORE_APPS
from .xdg_apps import applications

APPS = (
    ("Terminal", "Command line", ("xterm",)),
    ("System Monitor", "Processes and resource usage", ("ace-system-monitor",)),
    ("Calculator", "Basic arithmetic", ("xcalc",)),
    ("Text Editor", "Plain text editor", ("xedit",)),
    ("Steam", "Games and Steam Play", ("steam",)),
)


def available_apps():
    catalogue = APPS + tuple((name, description, (program,)) for name, description, program in STORE_APPS.values())
    available = [app for app in catalogue if all(shutil.which(binary) for binary in
                 ([app[2][0], app[2][-1]] if "-e" in app[2] else [app[2][0]]))]
    known = {app[0].casefold() for app in available}
    for app in applications():
        if app[0].casefold() not in known:
            available.append(app)
            known.add(app[0].casefold())
    return available


class Launcher(tk.Frame):
    def __init__(self, parent, status, on_launch=None):
        super().__init__(parent, bg=t.PANEL, padx=18, pady=16)
        self.status = status
        self.on_launch = on_launch
        self.search = tk.StringVar()
        self.search.trace_add("write", lambda *_: self.refresh())
        tk.Label(self, text="APPLICATIONS", bg=t.PANEL, fg=t.ORANGE,
                 font=(t.PIXEL, 10)).pack(anchor="w", pady=(0, 10))
        self.entry = tk.Entry(self, textvariable=self.search, bg=t.BG, fg=t.INK,
                              insertbackground=t.INK, font=(t.BODY, 15))
        self.entry.pack(fill="x", ipady=5)
        self.entry.bind("<Down>", self.focus_results)
        self.entry.bind("<Return>", lambda _: self.launch())
        scroll_area = tk.Frame(self, bg=t.PANEL)
        self.results = tk.Listbox(scroll_area, bg=t.PANEL, fg=t.INK, selectbackground=t.ORANGE,
                                  selectforeground=t.BG, activestyle="none", exportselection=False,
                                  borderwidth=0, height=5, font=(t.BODY, 15))
        scroll_area.pack(fill="x", pady=8)
        scrollbar = tk.Scrollbar(scroll_area, command=self.results.yview)
        scrollbar.pack(side="right", fill="y")
        self.results.configure(yscrollcommand=scrollbar.set)
        self.results.pack(side="left", fill="x", expand=True)
        self.results.bind("<Return>", lambda _: self.launch())
        self.results.bind("<Double-Button-1>", lambda _: self.launch())
        tk.Button(self, text="Open selected app", command=self.launch, bg=t.ORANGE,
                  fg=t.BG, font=(t.BODY, 14), padx=12, pady=4).pack(anchor="w")
        self.refresh()

    def focus_results(self, _):
        if self.matches:
            self.results.focus_set()
        return "break"

    def refresh(self):
        query = self.search.get().strip().casefold()
        self.matches = [app for app in available_apps() if query in " ".join(app[:2]).casefold()]
        self.results.delete(0, "end")
        for name, description, _ in self.matches:
            self.results.insert("end", f"{name}   /   {description}")
        if self.matches:
            self.results.selection_set(0)

    def launch(self):
        selection = self.results.curselection()
        if not selection:
            self.status.set("No matching application.")
            return
        name, _, command = self.matches[selection[0]]
        if name == "Steam" and Path("/etc/ace-os/steam-proton-setup").is_file():
            command = ("/usr/bin/python3", "/opt/ace-os/ace-gaming.py", "steam")
        try:
            subprocess.Popen(command)
        except OSError as error:
            self.status.set(f"Could not open {name}: {error.strerror}")
        else:
            self.status.set(f"Opened {name}")
            if self.on_launch is not None:
                self.on_launch()
