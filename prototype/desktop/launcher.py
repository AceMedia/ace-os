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
        if app[0].casefold() == "install steam" and "steam" in known:
            continue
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
        launch_app(self.matches[selection[0]], self.status, self.on_launch)


def launch_app(app, status, on_launch):
    name, _, command = app
    if name == "Steam" and Path("/etc/ace-os/steam-proton-setup").is_file():
        command = ("/usr/bin/python3", "/opt/ace-os/ace-gaming.py", "steam")
    try:
        if callable(command):
            command()
        else:
            subprocess.Popen(command)
    except OSError as error:
        status.set(f"Could not open {name}: {error.strerror}")
    else:
        status.set(f"Opened {name}")
        if on_launch is not None:
            on_launch()


class TileLauncher(tk.Frame):
    def __init__(self, parent, status, on_launch, shortcuts):
        super().__init__(parent, bg=t.PANEL, padx=14, pady=12)
        self.status = status
        self.on_launch = on_launch
        self.apps = (*shortcuts, *available_apps())
        self.search = tk.StringVar()
        tk.Label(self, text="ACE START", bg=t.PANEL, fg=t.ORANGE,
                 font=(t.PIXEL, 11)).pack(anchor="w", pady=(0, 8))
        tk.Label(self, text="Search apps and tools", bg=t.PANEL, fg=t.MUTED).pack(anchor="w")
        self.entry = tk.Entry(self, textvariable=self.search, font=(t.BODY, 15))
        self.entry.pack(fill="x", ipady=4, pady=(0, 10))
        area = tk.Frame(self, bg=t.PANEL)
        area.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(area, bg=t.PANEL, highlightthickness=0)
        scroll = tk.Scrollbar(area, command=self.canvas.yview)
        scroll.pack(side="right", fill="y")
        self.canvas.configure(yscrollcommand=scroll.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.tiles = tk.Frame(self.canvas, bg=t.PANEL)
        self.content = self.canvas.create_window(0, 0, window=self.tiles, anchor="nw")
        self.columns = 1
        self.tiles.bind("<Configure>", lambda _: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", self.resize)
        parent.bind("<MouseWheel>", lambda event: self.canvas.yview_scroll(-1 if event.delta > 0 else 1, "units"))
        parent.bind("<Button-4>", lambda _: self.canvas.yview_scroll(-1, "units"))
        parent.bind("<Button-5>", lambda _: self.canvas.yview_scroll(1, "units"))
        self.entry.bind("<Return>", self.open_first)
        self.entry.bind("<Down>", self.focus_first)
        self.search.trace_add("write", lambda *_: self.refresh())
        self.refresh()

    def resize(self, event):
        self.canvas.itemconfigure(self.content, width=event.width)
        columns = max(1, min(4, event.width // 145))
        if columns != self.columns:
            for column in range(self.columns):
                self.tiles.columnconfigure(column, weight=0)
            self.columns = columns
            self.refresh()

    def refresh(self):
        for child in self.tiles.winfo_children():
            child.destroy()
        query = self.search.get().strip().casefold()
        self.matches = [app for app in self.apps if query in " ".join(app[:2]).casefold()]
        self.buttons = []
        for column in range(self.columns):
            self.tiles.columnconfigure(column, weight=1, uniform="tiles")
        for index, app in enumerate(self.matches):
            name, description, _ = app
            colour = (t.CYAN, t.LIME, t.VIOLET, t.ORANGE)[index % 4]
            tile = tk.Button(self.tiles, text=f"{name}\n{description}", justify="left", anchor="nw",
                             bg=t.BG, fg=t.INK, activebackground=t.LINE, wraplength=125,
                             padx=8, pady=8, highlightthickness=1, highlightbackground=colour,
                             highlightcolor=colour, command=lambda item=app: launch_app(item, self.status, self.on_launch))
            tile.grid(row=index // self.columns, column=index % self.columns, padx=3, pady=3, sticky="nsew")
            tile.bind("<Return>", lambda _, item=app: launch_app(item, self.status, self.on_launch))
            self.buttons.append(tile)
        if not self.matches:
            tk.Label(self.tiles, text="No matching apps", bg=t.PANEL, fg=t.MUTED).grid(row=0, column=0, sticky="w")
        self.canvas.yview_moveto(0)

    def open_first(self, _):
        if self.matches:
            launch_app(self.matches[0], self.status, self.on_launch)

    def focus_first(self, _):
        if self.buttons:
            self.buttons[0].focus_set()
        return "break"
