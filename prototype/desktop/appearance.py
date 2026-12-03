"""Wallpaper and taskbar preferences for the full desktop."""
import json
import shutil
import subprocess
import tkinter as tk
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, simpledialog, ttk

from . import hardware_profile, desktop_widgets, effects, launcher, panel, theme as t, wallpaper, window_style


class Appearance:
    def __init__(self, config_dir=None):
        self.folder = Path(config_dir) if config_dir is not None else Path.home() / ".config/ace-os"
        self.picture = self.folder / "wallpaper.png"
        self.preferences = self.folder / "appearance.json"
        self.values = {"picture": False, "picture_fit": "Fit", "autohide": False, "theme": "dark",
                       "animated": True, "wallpaper_status": False, "wallpaper_status_motion": True,
                       "wallpaper_status_contrast": False, "wallpaper_status_position": "Centre",
                       "desktop_widgets": list(desktop_widgets.DEFAULTS),
                       "system_widget": True, "storage_widget": True,
                       "show_date": True, "clock_12h": False, "notifications": True, "taskbar_theme": True, "taskbar_capture": True, "taskbar_edge": "bottom", "taskbar_layout": "Left",
                       "taskbar_icons_only": False, "taskbar_pins": [], "taskbar_colour": "", "dither_density": "Standard",
                       "window_style": window_style.PRESETS["Ace Kit"].copy(), "window_presets": {}, "tester_mode": False,
                       "daily_updates": False, "auto_install_updates": False,
                       "last_update_check": "", "last_repository_head": "",
                       "screenshot_folder": "", "recording_folder": ""}
        self.values.update(hardware_profile.detect().appearance_defaults())
        try:
            stored = json.loads(self.preferences.read_text())
            for key in self.values:
                if key == "desktop_widgets":
                    continue
                value = stored.get(key)
                if key == "taskbar_pins":
                    self.values[key] = launcher.normalise_pins(value)
                    continue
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
                           "taskbar_layout": panel.LAYOUTS, "dither_density": wallpaper.DENSITIES,
                           "wallpaper_status_position": wallpaper.STATUS_POSITIONS,
                           "picture_fit": wallpaper.PICTURE_FITS}.get(key)
                if type(value) is type(self.values[key]) and (choices is None or value in choices):
                    if key == "taskbar_colour" and value:
                        if len(value) != 7 or not value.startswith("#") or any(c not in "0123456789abcdefABCDEF" for c in value[1:]):
                            continue
                    if key in ("screenshot_folder", "recording_folder") and value and not Path(value).is_absolute():
                        continue
                    self.values[key] = value
            if "desktop_widgets" in stored:
                self.values["desktop_widgets"] = desktop_widgets.normalise(stored["desktop_widgets"])
            else:
                self.values["desktop_widgets"] = [item for item in desktop_widgets.DEFAULTS
                                                  if self.values["system_widget" if item["id"] == "memory"
                                                                 else "storage_widget"]]
        except (OSError, ValueError, AttributeError):
            pass
        self.refresh = lambda: None
        self.chrome = window_style.WindowStyle(self.folder)

    def update(self, key, value, *, refresh=True):
        values = {**self.values, key: value}
        window_style.replace_file(self.preferences, json.dumps(values))
        self.values = values
        if refresh:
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
                self.update("theme", mode, refresh=False)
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
        from . import settings
        root = parent._root()
        settings.open_settings(root, getattr(root, "ace_persistent", False), "Desktop")

    def populate(self, window, desktop, taskbar):
        desktop_status = tk.StringVar()
        taskbar_status = tk.StringVar()

        def apply(key, value, status):
            try:
                self.update(key, value)
                status.set("Saved.")
                return True
            except OSError as error:
                status.set(str(error))
                return False

        def heading(parent, title):
            tk.Label(parent, text=title.upper(), font=(t.PIXEL, 9)).pack(anchor="w", pady=(8, 6))

        def check(parent, key, caption, status):
            variable = tk.BooleanVar(master=parent, value=self.values[key])

            def change():
                if not apply(key, variable.get(), status):
                    variable.set(self.values[key])

            ttk.Checkbutton(parent, text=caption, variable=variable, command=change).pack(anchor="w", pady=3)

        def select(parent, key, caption, options, status):
            row = tk.Frame(parent, bg=t.PANEL, padx=10, pady=4)
            row.pack(fill="x")
            tk.Label(row, text=caption, bg=t.PANEL).pack(side="left")
            picker = ttk.Combobox(row, values=tuple(options), state="readonly", width=16)
            picker.set(self.values[key])
            picker.bind("<<ComboboxSelected>>", lambda _: apply(key, picker.get(), status))
            picker.pack(side="right")

        def action_row(parent, actions):
            row = tk.Frame(parent)
            row.pack(fill="x", pady=4)
            buttons = [t.secondary_button(row, text=label, command=command) for label, command in actions]

            def arrange(event):
                used = row_index = column = 0
                for button in buttons:
                    width = button.winfo_reqwidth() + 6
                    if column and used + width > event.width:
                        row_index += 1
                        used = column = 0
                    button.grid(row=row_index, column=column, padx=(0, 6), pady=2, sticky="w")
                    column += 1
                    used += width

            row.bind("<Configure>", arrange)

        def choose():
            formats = "*.png *.gif *.ppm *.pgm"
            if wallpaper.Image:
                formats += " *.jpeg *.jpg *.webp"
            path = filedialog.askopenfilename(parent=window, title="Choose a wallpaper",
                                              filetypes=[("Images", formats)])
            if not path:
                return
            try:
                if wallpaper.Image:
                    wallpaper.open_picture(path)
                else:
                    tk.PhotoImage(master=window, file=path)
                self.folder.mkdir(parents=True, exist_ok=True)
                temporary = self.picture.with_suffix(".new")
                shutil.copyfile(path, temporary)
                temporary.replace(self.picture)
                apply("picture", True, desktop_status)
            except wallpaper.PICTURE_ERRORS as error:
                desktop_status.set(str(error))

        heading(desktop, "Wallpaper and widgets")
        action_row(desktop, (("Choose image…", choose),
                             ("Restore dither", lambda: apply("picture", False, desktop_status)),
                             ("Screensaver", lambda: effects.screensaver(window._root()))))
        if wallpaper.Image:
            select(desktop, "picture_fit", "Photo fit", wallpaper.PICTURE_FITS, desktop_status)
        select(desktop, "dither_density", "Wallpaper pixels", wallpaper.DENSITIES, desktop_status)
        for key, caption in (("animated", "Animate Ace dither"),
                             ("wallpaper_status", "Show ASCII logo and live system info"),
                             ("wallpaper_status_motion", "Rotate the ASCII wallpaper logo"),
                             ("wallpaper_status_contrast", "Use a solid backdrop for system info")):
            check(desktop, key, caption, desktop_status)
        select(desktop, "wallpaper_status_position", "System layer position",
               wallpaper.STATUS_POSITIONS, desktop_status)
        toggle = t.secondary_button(desktop, command=lambda: self.switch_theme(toggle))

        def sync_toggle(_=None):
            toggle.configure(text=f"Switch to {'light' if t.mode == 'dark' else 'dark'} mode")

        sync_toggle()
        window.bind("<<AceThemeChanged>>", sync_toggle, add="+")
        toggle.pack(anchor="w", pady=8)
        tk.Label(desktop, textvariable=desktop_status, fg=t.CYAN).pack(anchor="w")

        select(taskbar, "taskbar_edge", "Screen edge", panel.EDGES, taskbar_status)
        select(taskbar, "taskbar_layout", "App layout", panel.LAYOUTS, taskbar_status)
        for key, caption in (("autohide", "Automatically hide taskbar"),
                             ("taskbar_icons_only", "Show only app icons on taskbar")):
            check(taskbar, key, caption, taskbar_status)
        heading(taskbar, "Applets")
        applets = tk.Frame(taskbar, bg=t.BG)
        applets.pack(fill="x")
        columns = [tk.Frame(applets, bg=t.BG) for _ in range(2)]
        for column in columns:
            column.pack(side="left", anchor="n")
        for index, (key, caption) in enumerate((
                ("show_date", "Date by clock"), ("notifications", "Notifications"),
                ("clock_12h", "12-hour clock"),
                ("taskbar_theme", "Theme switch"), ("taskbar_capture", "Screen capture"),
                ("tester_mode", "Tester feedback"))):
            check(columns[index % len(columns)], key, caption, taskbar_status)
        def choose_panel_colour():
            _, colour = colorchooser.askcolor(self.values["taskbar_colour"] or t.PANEL, parent=window)
            if colour:
                apply("taskbar_colour", colour, taskbar_status)

        action_row(taskbar, (("Taskbar colour…", choose_panel_colour),
                             ("Use theme colour", lambda: apply("taskbar_colour", "", taskbar_status))))
        tk.Label(taskbar, textvariable=taskbar_status, fg=t.CYAN).pack(anchor="w")

    def open_window_style(self, parent, frame=None):
        if frame is None:
            window = t.app_window(parent)
            window.title("Window appearance")
            window.bind("<Escape>", lambda _: window.destroy())
            window.resizable(False, False)
            frame = tk.Frame(window, bg=t.BG)
            frame.pack(fill="both", expand=True)
        else:
            window = parent
        frame.columnconfigure(1, weight=1)
        tk.Label(frame, text="WINDOW APPEARANCE", fg=t.INK, font=(t.PIXEL, 11)).grid(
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

        t.secondary_button(frame, text="Choose border colour", command=choose_colour, font=(t.BODY, 11)).grid(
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
        t.secondary_button(buttons, text="Save preset…", command=save, font=(t.BODY, 11)).pack(side="left", padx=8)
        t.primary_button(buttons, text="Apply", command=apply, padx=18).pack(side="right", padx=8)
        tk.Label(frame, textvariable=status, fg=t.CYAN, wraplength=320, justify="left",
                 anchor="w").grid(row=7, columnspan=2, sticky="ew", padx=8, pady=(0, 8))
