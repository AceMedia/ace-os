from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import tkinter as tk
from tkinter import ttk
from . import power, theme as t
from .catalogue import APPS as STORE_APPS
from .xdg_apps import applications

APPS = (
    ("Terminal", "Command line", ("ace-terminal",)),
    ("System Monitor", "Processes and resource usage", ("ace-system-monitor",)),
    ("Calculator", "Basic arithmetic", ("xcalc",)),
    ("Text Editor", "Plain text editor", ("xedit",)),
)


PIN_LIMIT = 6


def normalise_pins(pins):
    if not isinstance(pins, list):
        return []
    return list(dict.fromkeys(name for name in pins if isinstance(name, str) and name.strip()))[:PIN_LIMIT]


def toggle_pin(preferences, status, name):
    pins = list(preferences.values["taskbar_pins"])
    adding = name not in pins
    if adding and len(pins) >= PIN_LIMIT:
        status.set(f"The taskbar supports up to {PIN_LIMIT} pinned apps.")
        return
    if adding:
        pins.append(name)
    else:
        pins.remove(name)
    try:
        preferences.update("taskbar_pins", pins)
    except OSError as error:
        status.set(f"Could not save taskbar pins. {error}")
    else:
        status.set(f"Pinned {name} to the taskbar" if adding else f"Unpinned {name}")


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


GAMING_HELPER = Path("/opt/ace-os/ace-gaming.py")


def gaming_session_available():
    return GAMING_HELPER.is_file() and shutil.which("steam") is not None


def gaming_session_action():
    render_nodes = Path("/dev/dri").glob("renderD*")
    if shutil.which("gamescope") and any(os.access(node, os.R_OK | os.W_OK) for node in render_nodes):
        return "session"
    return "big-picture"


def gaming_failure(code, output):
    if "VK_EXT_physical_device_drm" in output or "supports no DRM format modifiers" in output:
        return "Gamescope needs Vulkan DRM support. Open Steam from the desktop on this display."
    details = output.strip().splitlines()
    return details[-1] if details else f"Gaming Mode exited with status {code}."


def start_gaming_session(desktop, status):
    action = gaming_session_action()
    with tempfile.TemporaryFile() as output:
        process = subprocess.Popen([sys.executable, str(GAMING_HELPER), action],
                                   stdout=subprocess.DEVNULL, stderr=output)

        def finished():
            code = process.poll()
            if code is None:
                desktop.after(350, finished)
                return
            with errors:
                if code == 0:
                    status.set("Returned to the Ace desktop." if action == "session"
                               else "Steam Big Picture requested.")
                    return
                errors.seek(max(0, errors.seek(0, 2) - 2048))
                status.set(gaming_failure(code, errors.read().decode(errors="replace")))

        errors = os.fdopen(os.dup(output.fileno()), "rb")
    desktop.after(350, finished)


class Launcher(tk.Frame):
    def __init__(self, parent, status, on_launch=None):
        super().__init__(parent, bg=t.PANEL, padx=18, pady=16)
        self.status = status
        self.on_launch = on_launch
        self.catalogue = available_apps()
        self.search = tk.StringVar()
        self.search.trace_add("write", lambda *_: self.refresh())
        power.add_controls(self, "APPLICATIONS", on_launch)
        self.entry = ttk.Entry(self, textvariable=self.search, font=(t.BODY, 15))
        self.entry.pack(fill="x", ipady=5)
        self.entry.bind("<FocusIn>", self.refresh_catalogue)
        self.entry.bind("<Down>", self.focus_results)
        self.entry.bind("<Return>", lambda _: self.launch())
        scroll_area = tk.Frame(self, bg=t.PANEL)
        self.results = tk.Listbox(scroll_area, bg=t.PANEL, fg=t.INK, selectbackground=t.ORANGE,
                                  selectforeground=t.ON_ACCENT, activestyle="none", exportselection=False,
                                  borderwidth=0, highlightthickness=1, highlightbackground=t.LINE,
                                  highlightcolor=t.FIELD_COLOURS[t.mode][1], height=5, font=(t.BODY, 15))
        scroll_area.pack(fill="x", pady=8)
        scrollbar = ttk.Scrollbar(scroll_area, orient="vertical", command=self.results.yview)
        scrollbar.pack(side="right", fill="y")
        self.results.configure(yscrollcommand=scrollbar.set)
        self.results.pack(side="left", fill="x", expand=True)
        self.results.bind("<Return>", lambda _: self.launch())
        self.results.bind("<Double-Button-1>", lambda _: self.launch())
        t.primary_button(self, text="Open selected app", command=self.launch).pack(anchor="w")
        self.refresh()

    def focus_results(self, _):
        if self.matches:
            self.results.focus_set()
        return "break"

    def refresh_catalogue(self, _event=None):
        catalogue = available_apps()
        if catalogue != self.catalogue:
            self.catalogue = catalogue
            self.refresh()

    def refresh(self):
        query = self.search.get().strip().casefold()
        self.matches = [app for app in self.catalogue if query in " ".join(app[:2]).casefold()]
        self.results.delete(0, "end")
        for name, description, _ in self.matches:
            self.results.insert("end", f"{name}   /   {description}")
        if self.matches:
            self.results.selection_set(0)
            self.results.selection_anchor(0)
            self.results.activate(0)
            self.results.see(0)

    def launch(self):
        selection = self.results.curselection()
        if not selection:
            self.status.set("No matching application.")
            return
        launch_app(self.matches[selection[0]], self.status, self.on_launch)


def launch_app(app, status, on_launch):
    name, _, command = app
    if name.casefold() in {"steam", "install steam"} and GAMING_HELPER.is_file():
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


TILE_ICONS = {
    "Files": ("00110000", "01111000", "01000110", "01111110", "10000001", "10000001", "11111111", "00000000"),
    "Terminal": ("11111111", "10000001", "11000001", "10100001", "11000001", "10011101", "10000001", "11111111"),
    "Task Manager": ("00000000", "00000110", "00000110", "00110110", "00110110", "10110110", "10110110", "11111111"),
    "Settings": ("00111100", "01100110", "11000011", "10011001", "10011001", "11000011", "01100110", "00111100"),
    "App Store": ("00011000", "00100100", "01111110", "01000010", "01011010", "01000010", "01111110", "00000000"),
    "Steam": ("00000110", "00001001", "00001001", "00010110", "01110000", "10010000", "10010000", "01100000"),
    "Calculator": ("01111110", "01000010", "01111110", "01011010", "01000010", "01011010", "01000010", "01111110"),
    "Text Editor": ("01111000", "01001100", "01000100", "01011100", "01000100", "01011100", "01000100", "01111100"),
}

FOLDER_ICON = TILE_ICONS["Files"]
APP_ICON = ("01111110", "11000011", "10100101", "10000001", "10000001", "10100101", "11000011", "01111110")


def tile_icon(parent, name, colour, folder=False):
    icon = tk.PhotoImage(master=parent, width=24, height=24)
    glyph = FOLDER_ICON if folder else TILE_ICONS.get(name, APP_ICON)
    for y, row in enumerate(glyph):
        for x, pixel in enumerate(row):
            if pixel == "1":
                icon.put(colour, to=(x * 3, y * 3, x * 3 + 3, y * 3 + 3))
    return icon


class TileLauncher(tk.Frame):
    def __init__(self, parent, status, on_launch, shortcuts, folders, preferences=None):
        super().__init__(parent, bg=t.PANEL, padx=14, pady=12)
        self.status = status
        self.on_launch = on_launch
        self.preferences = preferences
        self.tile_images = {}
        pinned = {app[0] for app in shortcuts}
        self.groups = (("QUICK TOOLS", shortcuts), ("FOLDERS", folders),
                       ("APPS", sorted((app for app in available_apps() if app[0] not in pinned),
                                       key=lambda app: app[0].casefold())))
        self.search = tk.StringVar()
        power.add_controls(self, "ACE START", on_launch)
        tk.Label(self, text="Search apps and tools", bg=t.PANEL, fg=t.MUTED).pack(anchor="w")
        self.entry = ttk.Entry(self, textvariable=self.search, font=(t.BODY, 15))
        self.entry.pack(fill="x", ipady=4, pady=(0, 10))
        area = tk.Frame(self, bg=t.PANEL)
        area.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(area, bg=t.PANEL, highlightthickness=0)
        scroll = ttk.Scrollbar(area, orient="vertical", command=self.canvas.yview)
        scroll.pack(side="right", fill="y")
        self.canvas.configure(yscrollcommand=scroll.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.tiles = tk.Frame(self.canvas, bg=t.PANEL)
        self.content = self.canvas.create_window(0, 0, window=self.tiles, anchor="nw")
        self.columns = 1
        self.rendered = None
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
        query = self.search.get().strip().casefold()
        visible = [(heading, [app for app in apps if query in " ".join(app[:2]).casefold()])
                   for heading, apps in self.groups]
        layout = self.columns, visible
        if layout == self.rendered:
            return
        self.rendered = layout
        for child in self.tiles.winfo_children():
            child.destroy()
        self.matches = []
        self.buttons = []
        for column in range(self.columns):
            self.tiles.columnconfigure(column, weight=1, uniform="tiles")
        row = 0
        for heading, matches in visible:
            if not matches:
                continue
            tk.Label(self.tiles, text=heading, bg=t.PANEL, fg=t.MUTED, font=(t.PIXEL, 8)).grid(
                row=row, column=0, columnspan=self.columns, sticky="w", padx=4, pady=(9, 4))
            row += 1
            for index, app in enumerate(matches):
                name, description, _ = app
                colour = (t.CYAN, t.LIME, t.VIOLET, t.ORANGE)[index % 4]
                action = lambda item=app: launch_app(item, self.status, self.on_launch)
                icon_key = name, colour, heading == "FOLDERS"
                if icon_key not in self.tile_images:
                    self.tile_images[icon_key] = tile_icon(self.tiles, *icon_key)
                image = self.tile_images[icon_key]
                tile = tk.Button(self.tiles, text=name, image=image, compound="top", justify="center",
                                 bg=t.BG, fg=t.INK, activebackground=t.LINE, wraplength=130,
                                 padx=6, pady=10, highlightthickness=1, highlightbackground=colour,
                                 highlightcolor=colour, command=action)
                tile.ace_image = image
                tile.grid(row=row + index // self.columns, column=index % self.columns,
                          padx=3, pady=3, sticky="nsew")
                tile.bind("<Return>", lambda _, invoke=action: invoke())
                tile.bind("<Button-3>", lambda event, invoke=action, info=description,
                          pin=name if heading == "APPS" else None: self.context(event, invoke, info, pin))
                self.buttons.append(tile)
            self.matches.extend(matches)
            row += (len(matches) + self.columns - 1) // self.columns
        if not self.matches:
            tk.Label(self.tiles, text="No matching apps or folders", bg=t.PANEL, fg=t.MUTED).grid(row=0, column=0, sticky="w")
        self.canvas.yview_moveto(0)

    def context(self, event, action, description, pin=None):
        menu = tk.Menu(self, tearoff=False)
        # Keep the override-redirect Start popup open while its context menu has focus.
        self.winfo_toplevel().ace_context = menu
        menu.add_command(label="Open", command=action)
        if pin is not None and self.preferences is not None:
            pinned = pin in self.preferences.values["taskbar_pins"]
            menu.add_command(label="Unpin from taskbar" if pinned else "Pin to taskbar",
                             command=lambda: toggle_pin(self.preferences, self.status, pin))
        menu.add_separator()
        menu.add_command(label=description, state="disabled")
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def open_first(self, _):
        if self.matches:
            launch_app(self.matches[0], self.status, self.on_launch)

    def focus_first(self, _):
        if self.buttons:
            self.buttons[0].focus_set()
        return "break"
