"""Wallpaper and taskbar preferences for the full desktop."""
import json
import shutil
import subprocess
import tkinter as tk
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, simpledialog, ttk

from . import effects, panel, theme as t, wallpaper, window_style


class Appearance:
    def __init__(self, config_dir=None):
        self.folder = Path(config_dir) if config_dir is not None else Path.home() / ".config/ace-os"
        self.picture = self.folder / "wallpaper.png"
        self.preferences = self.folder / "appearance.json"
        self.values = {"picture": False, "autohide": False, "theme": "dark",
                       "animated": True, "system_widget": True, "storage_widget": True,
                       "show_date": True, "notifications": True, "taskbar_edge": "bottom", "taskbar_layout": "Left",
                       "taskbar_icons_only": False, "taskbar_colour": "", "dither_density": "Standard",
                       "window_style": window_style.PRESETS["Ace Kit"].copy(), "window_presets": {}, "tester_mode": False,
                       "daily_updates": False, "auto_install_updates": False,
                       "last_update_check": "", "last_repository_head": ""}
        try:
            stored = json.loads(self.preferences.read_text())
            for key in self.values:
                value = stored.get(key)
                if key == "window_style":
                    current = window_style.validate(value)
                    if current in (
                        {**window_style.PRESETS["Ace Kit"], "radius": 5},
                        {**window_style.PRESETS["Ace Kit"], "radius": 8},
                    ):
                        current = window_style.PRESETS["Ace Kit"].copy()
                    self.values[key] = current or self.values[key]
                    continue
                if key == "window_presets":
                    self.values[key] = window_style.saved_presets(value)
                    continue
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
        self.chrome = window_style.WindowStyle(self.folder)

    def update(self, key, value):
        values = {**self.values, key: value}
        window_style.replace_file(self.preferences, json.dumps(values))
        self.values = values
        self.refresh()

    def switch_theme(self, control):
        root = control._root()
        mode = "light" if t.mode == "dark" else "dark"
        x, y = control.winfo_pointerxy()
        left, top = control.winfo_rootx(), control.winfo_rooty()
        width, height = control.winfo_width(), control.winfo_height()
        if not (left <= x < left + width and top <= y < top + height):
            x, y = left + width // 2, top + height // 2

        def notify(widget):
            if isinstance(widget, (tk.Tk, tk.Toplevel)) and widget.winfo_ismapped():
                widget.event_generate("<<AceThemeChanged>>")
            for child in widget.winfo_children():
                notify(child)

        def change():
            try:
                self.update("theme", mode)
            except OSError as error:
                root.ace_status.set(f"Could not save the desktop theme. {error}")
                return
            t.apply(root, mode)
            try:
                self.chrome.apply(self.values["window_style"], mode)
            except (OSError, subprocess.SubprocessError) as error:
                root.ace_status.set(f"Could not update the window frames. {error}")
            self.refresh()
            notify(root)

        effects.ripple(root, (x, y), change)

    def open(self, parent):
        window = t.app_window(parent)
        window.title("Desktop appearance")
        window.resizable(False, False)
        frame = tk.Frame(window, bg=t.BG)
        frame.pack(fill="both", expand=True)
        header = tk.Frame(frame, bg=t.PANEL, padx=14, pady=12)
        header.pack(fill="x")
        tk.Label(header, text="DESKTOP APPEARANCE", fg=t.ORANGE, bg=t.PANEL,
                 font=(t.PIXEL, 11)).pack(anchor="w")
        tk.Frame(frame, height=1, bg=t.CYAN).pack(fill="x", pady=(0, 10))
        tk.Button(frame, text="Window borders, corners and shadows…",
                  command=lambda: self.open_window_style(window)).pack(fill="x", pady=(0, 6))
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

        def sync_toggle(_=None):
            next_mode = "light" if t.mode == "dark" else "dark"
            toggle.configure(text=f"Switch to {next_mode} mode")

        toggle = tk.Button(frame, command=lambda: self.switch_theme(toggle))
        sync_toggle()
        window.bind("<<AceThemeChanged>>", sync_toggle)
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
                             ("tester_mode", "Show tester feedback button"),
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


    def open_window_style(self, parent):
        window = t.app_window(parent)
        window.title("Window appearance")
        window.bind("<Escape>", lambda _: window.destroy())
        window.resizable(False, False)
        frame = tk.Frame(window, bg=t.BG)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)
        tk.Label(frame, text="WINDOW APPEARANCE", fg=t.ORANGE, font=(t.PIXEL, 11)).grid(
            row=0, columnspan=2, sticky="w", pady=(8, 12))
        values = self.values["window_style"]
        preset = ttk.Combobox(frame, state="readonly", values=(*window_style.PRESETS, *self.values["window_presets"]))
        tk.Label(frame, text="Preset").grid(row=1, column=0, sticky="w", padx=(8, 16))
        preset.grid(row=1, column=1, sticky="ew", padx=(0, 8))
        def select_all(event):
            event.widget.selection_range(0, "end")
            event.widget.icursor("end")
            return "break"

        variables = {}
        for row, (key, label) in enumerate((
            ("width", "Border thickness (px)"), ("shadow", "Shadow strength (%)"),
        ), start=3):
            tk.Label(frame, text=label).grid(row=row, column=0, sticky="w", padx=(8, 16))
            variable = variables[key] = tk.StringVar(value=values[key])
            control = ttk.Spinbox(frame, from_=0, to=window_style.LIMITS[key], textvariable=variable, width=9)
            control.grid(row=row, column=1, sticky="ew", padx=(0, 8), pady=4)
            control.bind("<Control-a>", select_all)
        radius = variables["radius"] = tk.IntVar(value=values["radius"])
        tk.Label(frame, text="Corner radius (px)").grid(row=2, column=0, sticky="sw", padx=(8, 16), pady=5)
        slider = tk.Scale(frame, from_=0, to=window_style.LIMITS["radius"], variable=radius,
                          orient="horizontal", length=165, sliderlength=16, width=10,
                          highlightthickness=0, borderwidth=0, troughcolor=t.LINE, activebackground=t.ORANGE)
        slider.grid(row=2, column=1, sticky="ew", padx=(0, 8))
        colour = tk.StringVar(value=values["colour"])
        status = tk.StringVar()

        def choose_colour():
            initial = colour.get()
            if not window_style.validate({**window_style.PRESETS["Ace Kit"], "colour": initial}):
                initial = window_style.PRESETS["Ace Kit"]["colour"]
            _, chosen = colorchooser.askcolor(initial, parent=window)
            if chosen:
                colour.set(chosen)

        tk.Button(frame, text="Choose border colour", command=choose_colour).grid(
            row=5, column=0, sticky="w", padx=(8, 16))
        colour_entry = ttk.Entry(frame, textvariable=colour, width=9)
        colour_entry.grid(row=5, column=1, sticky="ew", padx=(0, 8))
        colour_entry.bind("<Control-a>", select_all)

        def read_controls():
            try:
                candidate = {key: int(variable.get()) for key, variable in variables.items()}
            except ValueError:
                return None
            return window_style.validate({**candidate, "colour": colour.get().strip()})

        def match(settings):
            for name, item in {**window_style.PRESETS, **self.values["window_presets"]}.items():
                if item == settings:
                    return name
            return "Custom"

        def load(_):
            nonlocal pending_radius
            if pending_radius is not None:
                window.after_cancel(pending_radius)
                pending_radius = None
            settings = window_style.PRESETS.get(preset.get()) or self.values["window_presets"][preset.get()]
            for key, variable in variables.items():
                variable.set(settings[key])
            colour.set(settings["colour"])
            status.set("Press Apply to use this preset.")

        def redraw_frames():
            def notify(widget):
                if isinstance(widget, tk.Toplevel) and widget.winfo_ismapped():
                    widget.event_generate("<<AceWindowStyle>>")
                for child in widget.winfo_children():
                    notify(child)

            notify(window._root())

        pending_radius = None

        def preview_radius():
            nonlocal pending_radius
            pending_radius = None
            settings = {**self.values["window_style"], "radius": radius.get()}
            if settings == self.values["window_style"]:
                return
            try:
                self.chrome.apply(settings, self.values["theme"])
                self.update("window_style", settings)
                redraw_frames()
                preset.set(match(read_controls()))
                status.set("Corner radius saved.")
            except (OSError, subprocess.SubprocessError) as error:
                status.set(f"Could not update the corner radius. {error}")

        def queue_radius(_):
            nonlocal pending_radius
            if pending_radius is not None:
                window.after_cancel(pending_radius)
            pending_radius = window.after(220, preview_radius)

        def move_radius(event):
            left, _ = slider.coords(0)
            right, _ = slider.coords(window_style.LIMITS["radius"])
            if right > left:
                slider.set(round(window_style.LIMITS["radius"] * (event.x - left) / (right - left)))
            return "break"

        def release_radius(event):
            move_radius(event)
            if pending_radius is not None:
                window.after_cancel(pending_radius)
                preview_radius()
            return "break"

        slider.configure(command=queue_radius)
        slider.bind("<Button-1>", move_radius)
        slider.bind("<B1-Motion>", move_radius)
        slider.bind("<ButtonRelease-1>", release_radius)

        def apply():
            nonlocal pending_radius
            if pending_radius is not None:
                window.after_cancel(pending_radius)
                pending_radius = None
            settings = read_controls()
            if settings is None:
                status.set("Enter values within the spinner limits and a colour like #60505e.")
                return
            try:
                self.chrome.apply(settings, self.values["theme"])
                self.update("window_style", settings)
                redraw_frames()
                preset.set(match(settings))
                status.set("Applied and saved.")
            except (OSError, subprocess.SubprocessError) as error:
                status.set(f"Could not apply window settings. {error}")

        def save():
            settings = read_controls()
            if settings is None:
                status.set("Enter valid window settings before saving a preset.")
                return
            name = simpledialog.askstring("Save window preset", "Preset name", parent=window)
            if name is None:
                return
            name = name.strip()
            if not 0 < len(name) <= 32 or name in (*window_style.PRESETS, "Custom"):
                status.set("Use a new name between 1 and 32 characters.")
                return
            if name in self.values["window_presets"] and not messagebox.askyesno(
                "Replace window preset", f"Replace {name}?", parent=window
            ):
                return
            try:
                self.update("window_presets", {**self.values["window_presets"], name: settings})
                preset.configure(values=(*window_style.PRESETS, *self.values["window_presets"]))
                preset.set(name)
                status.set("Preset saved.")
            except OSError as error:
                status.set(f"Could not save the preset. {error}")

        preset.set(match(values))
        preset.bind("<<ComboboxSelected>>", load)
        buttons = tk.Frame(frame)
        buttons.grid(row=6, columnspan=2, sticky="ew", pady=(12, 4))
        tk.Button(buttons, text="Save preset…", command=save).pack(side="left", padx=8)
        tk.Button(buttons, text="Apply", command=apply, bg=t.ORANGE, fg="#211d25",
                  padx=18).pack(side="right", padx=8)
        tk.Label(frame, textvariable=status, fg=t.CYAN, wraplength=320, justify="left",
                 anchor="w").grid(row=7, columnspan=2, sticky="ew", padx=8, pady=(0, 8))
