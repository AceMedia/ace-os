"""Wallpaper and taskbar preferences for the full desktop."""
import json
import shutil
import tkinter as tk
from pathlib import Path
from tkinter import colorchooser, filedialog, ttk

from . import effects, panel, theme as t, wallpaper


class Appearance:
    def __init__(self, config_dir=None):
        self.folder = Path(config_dir) if config_dir is not None else Path.home() / ".config/ace-os"
        self.picture = self.folder / "wallpaper.png"
        self.preferences = self.folder / "appearance.json"
        self.values = {"picture": False, "autohide": False, "theme": "dark",
                       "animated": True, "system_widget": True, "storage_widget": True,
                       "show_date": True, "notifications": True, "taskbar_edge": "bottom", "taskbar_layout": "Left",
                       "taskbar_icons_only": False, "taskbar_colour": "", "dither_density": "Standard"}
        try:
            stored = json.loads(self.preferences.read_text())
            for key in self.values:
                value = stored.get(key)
                choices = {"theme": t.PALETTES, "taskbar_edge": panel.EDGES,
                           "taskbar_layout": panel.LAYOUTS, "dither_density": wallpaper.DENSITIES}.get(key)
                if type(value) is type(self.values[key]) and (choices is None or value in choices):
                    if key == "taskbar_colour" and value:
                        if len(value) != 7 or not value.startswith("#") or any(c not in "0123456789abcdefABCDEF" for c in value[1:]):
                            continue
                    self.values[key] = value
        except (OSError, ValueError, AttributeError):
            pass
        self.refresh = lambda: None

    def update(self, key, value):
        values = {**self.values, key: value}
        self.folder.mkdir(parents=True, exist_ok=True)
        temporary = self.preferences.with_suffix(".new")
        temporary.write_text(json.dumps(values))
        temporary.replace(self.preferences)
        self.values = values
        self.refresh()

    def open(self, parent):
        window = t.app_window(parent)
        window.title("Desktop appearance")
        window.resizable(False, False)
        frame = tk.Frame(window, bg=t.BG)
        frame.pack(fill="both", expand=True)
        tk.Label(frame, text="DESKTOP APPEARANCE", fg=t.ORANGE, bg=t.BG,
                 font=(t.PIXEL, 11)).pack(anchor="w", pady=(0, 18))
        status = tk.StringVar()
        hide = tk.BooleanVar(value=self.values["autohide"])

        def apply(key, value):
            try:
                self.update(key, value)
                status.set("Saved.")
            except OSError as error:
                status.set(str(error))
                hide.set(self.values["autohide"])

        def choose():
            path = filedialog.askopenfilename(parent=window, title="Choose a wallpaper",
                                              filetypes=[("Images", "*.png *.gif *.ppm *.pgm")])
            if not path:
                return
            try:
                tk.PhotoImage(master=window, file=path)
                self.folder.mkdir(parents=True, exist_ok=True)
                temporary = self.picture.with_suffix(".new")
                shutil.copyfile(path, temporary)
                temporary.replace(self.picture)
                apply("picture", True)
            except (OSError, tk.TclError) as error:
                status.set(str(error))

        root = parent
        while root.master is not None:
            root = root.master

        def switch(event=None):
            next_mode = "light" if t.mode == "dark" else "dark"

            def change():
                apply("theme", next_mode)
                t.apply(root, self.values["theme"])
                self.refresh()
                toggle.configure(text="Switch to " + ("light" if t.mode == "dark" else "dark") + " mode")

            origin = (toggle.winfo_pointerx(), toggle.winfo_pointery()) if event is None else (event.x_root, event.y_root)
            effects.ripple(root, origin, change)

        toggle = tk.Button(frame, text="Switch to " + ("light" if t.mode == "dark" else "dark") + " mode", command=switch)
        toggle.pack(anchor="w", pady=4)
        tk.Button(frame, text="Preview pixel screensaver", command=lambda: effects.screensaver(root)).pack(anchor="w", pady=4)
        tk.Button(frame, text="Choose wallpaper…", command=choose).pack(anchor="w", pady=4)
        tk.Button(frame, text="Restore Ace dither", command=lambda: apply("picture", False)).pack(anchor="w", pady=4)
        density_row = tk.Frame(frame, bg=t.PANEL, padx=8, pady=5)
        density_row.pack(fill="x")
        tk.Label(density_row, text="Wallpaper pixels", bg=t.PANEL, fg=t.INK).pack(side="left")
        density = ttk.Combobox(density_row, values=tuple(wallpaper.DENSITIES), state="readonly", width=12)
        density.set(self.values["dither_density"])
        density.bind("<<ComboboxSelected>>", lambda _: apply("dither_density", density.get()))
        density.pack(side="right")
        tk.Checkbutton(frame, text="Automatically hide taskbar", variable=hide,
                       command=lambda: apply("autohide", hide.get()), bg=t.BG, fg=t.INK,
                       selectcolor=t.PANEL, activebackground=t.BG, activeforeground=t.INK).pack(anchor="w", pady=8)
        for key, caption in (("animated", "Animate Ace wallpaper"),
                             ("system_widget", "Show memory widget"),
                             ("storage_widget", "Show storage widget"),
                             ("show_date", "Show date beside clock"),
                             ("notifications", "Show notifications button"),
                             ("taskbar_icons_only", "Show only app icons on taskbar")):
            variable = tk.BooleanVar(value=self.values[key])
            control = tk.Checkbutton(frame, text=caption, variable=variable,
                                     command=lambda k=key, v=variable: apply(k, v.get()))
            control.ace_variable = variable
            control.pack(anchor="w")
        tk.Label(frame, text="Taskbar edge", bg=t.BG, fg=t.INK).pack(anchor="w", pady=(10, 0))
        edge = ttk.Combobox(frame, values=panel.EDGES, state="readonly", width=14)
        edge.set(self.values["taskbar_edge"])
        edge.bind("<<ComboboxSelected>>", lambda _: apply("taskbar_edge", edge.get()))
        edge.pack(anchor="w", pady=(0, 6))
        tk.Label(frame, text="Taskbar app layout", bg=t.BG, fg=t.INK).pack(anchor="w")
        layout = ttk.Combobox(frame, values=panel.LAYOUTS, state="readonly", width=14)
        layout.set(self.values["taskbar_layout"])
        layout.bind("<<ComboboxSelected>>", lambda _: apply("taskbar_layout", layout.get()))
        layout.pack(anchor="w", pady=(0, 6))
        colours = tk.Frame(frame, bg=t.BG)
        colours.pack(anchor="w", pady=4)

        def choose_panel_colour():
            _, colour = colorchooser.askcolor(self.values["taskbar_colour"] or t.PANEL, parent=window)
            if colour:
                apply("taskbar_colour", colour)

        tk.Button(colours, text="Taskbar colour", command=choose_panel_colour).pack(side="left")
        tk.Button(colours, text="Use theme colour", command=lambda: apply("taskbar_colour", "")).pack(side="left", padx=5)
        tk.Label(frame, textvariable=status, bg=t.BG, fg=t.CYAN, wraplength=320).pack(anchor="w")
