"""Keyboard and libinput preferences for an Ace X11 session."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import tkinter as tk
from tkinter import ttk

from . import theme, touch_layout

PROPERTIES = {"speed": "libinput Accel Speed", "left": "libinput Left Handed Enabled",
              "tap": "libinput Tapping Enabled", "natural": "libinput Natural Scrolling Enabled",
              "tap_drag": "libinput Tapping Drag Enabled",
              "drag_lock": "libinput Tapping Drag Lock Enabled",
              "middle": "libinput Middle Emulation Enabled",
              "horizontal": "libinput Horizontal Scroll Enabled",
              "typing_guard": "libinput Disable While Typing Enabled"}
POINTER_LABELS = {
    "left": "Left-handed buttons",
    "tap": "Tap to click",
    "natural": "Natural scrolling",
    "tap_drag": "Tap and drag",
    "drag_lock": "Keep dragging when lifting a finger",
    "middle": "Middle click with both buttons",
    "horizontal": "Horizontal scrolling",
    "typing_guard": "Disable the touchpad while typing",
}
PROFILES = ("Adaptive", "Flat", "Custom")
PROFILE_PROP = "libinput Accel Profile Enabled"
PROFILE_AVAILABLE = "libinput Accel Profiles Available"
METHODS = {
    "click": ("libinput Click Method Enabled", "libinput Click Methods Available",
              ("Bottom corners", "Finger count"), "Physical click method"),
    "scroll": ("libinput Scroll Method Enabled", "libinput Scroll Methods Available",
               ("Two fingers", "Edge", "Button"), "Scroll method"),
}
LAYOUTS = Path("/usr/share/X11/xkb/rules/base.lst")


def command(*args):
    p = subprocess.run(args, text=True, capture_output=True, timeout=3,
                       env={**os.environ, "LC_ALL": "C"})
    if p.returncode:
        raise OSError(p.stderr.strip() or f"{args[0]} exited with status {p.returncode}")
    return p.stdout


def config_path():
    return Path.home() / ".config/ace-os/input.json"


def read():
    try:
        data = json.loads(config_path().read_text())
        if isinstance(data, dict):
            return {key: value for key, value in data.items()
                    if key in ("keyboard", "devices") and isinstance(value, dict)}
    except (OSError, ValueError):
        pass
    return {}


def write(data):
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as f:
        try:
            json.dump(data, f)
            f.flush()
            os.replace(f.name, path)
        finally:
            Path(f.name).unlink(missing_ok=True)


def keyboard_catalogue(section):
    result = []
    try:
        active = False
        for line in LAYOUTS.read_text().splitlines():
            if line.startswith("!"):
                active = line.strip() == f"! {section}"
            elif active and line.strip():
                key, description = line.strip().split(None, 1)
                result.append((key, description))
    except (OSError, ValueError):
        pass
    return result


def layouts():
    return {
        key: description for key, description in keyboard_catalogue("layout")
    }


def models():
    return {key: description for key, description in keyboard_catalogue("model")}


def variants(layout):
    prefix = f"{layout}: "
    return {"": "Default", **{key: description.removeprefix(prefix)
                              for key, description in keyboard_catalogue("variant")
                              if description.startswith(prefix)}}


def keyboard():
    current = {}
    try:
        query = command("setxkbmap", "-query")
        current.update(re.findall(r"^(model|layout|variant):[ \t]*(.*)$", query, re.M))
        if "layout" in current:
            current.setdefault("variant", "")
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        m = re.search(r"auto repeat delay:\s*(\d+)\s+repeat rate:\s*(\d+)", command("xset", "q"))
        if m:
            current.update(delay=int(m[1]), rate=int(m[2]))
    except (OSError, subprocess.SubprocessError):
        pass
    return current


def profile_bits(raw, key):
    match = re.search(r"^\s*" + re.escape(key) + r" \(\d+\):[ \t]*([01](?:,[ \t]*[01]){1,2})[ \t]*$", raw, re.M)
    return tuple(map(int, match[1].split(","))) if match else ()


def scalar_property(raw, prop):
    value = re.search(r"^\s*" + re.escape(prop) + r" \(\d+\):[ \t]*(-?[\d.]+)[ \t]*$", raw, re.M)
    return value[1] if value else None


def pointers():
    result = {}
    for line in command("xinput", "--list", "--short").splitlines():
        found = re.search(r"([^↳⎡⎜⎣]+?)\s+id=(\d+)\s+\[slave\s+pointer", line)
        if not found:
            continue
        name, xid = found[1].strip(), found[2]
        try:
            raw = command("xinput", "list-props", xid)
        except (OSError, subprocess.SubprocessError):
            continue
        props, defaults = {}, {}
        for key, prop in PROPERTIES.items():
            convert = float if key == "speed" else int
            current = scalar_property(raw, prop)
            default = scalar_property(raw, f"{prop} Default")
            if current is not None:
                props[key] = convert(current)
                if default is not None:
                    defaults[key] = convert(default)
        for key, (prop, offered_prop, labels, _) in {
                **METHODS, "profile": (PROFILE_PROP, PROFILE_AVAILABLE, PROFILES, "Pointer acceleration")
        }.items():
            enabled, offered = (profile_bits(raw, name) for name in (prop, offered_prop))
            if not enabled or len(enabled) != len(offered) or len(enabled) > len(labels) or sum(enabled) > 1:
                continue
            options = tuple(label for label, supported in zip(labels, offered)
                            if supported and label != "Custom")
            if key == "scroll":
                options += ("Off",)
            current = labels[enabled.index(1)] if sum(enabled) == 1 else "Off"
            if len(options) > 1 and current in options:
                props[key] = current
                props[f"{key}_options"] = options
                props[f"{key}_width"] = len(enabled)
                default = profile_bits(raw, f"{prop} Default")
                if len(default) == len(enabled) and sum(default) <= 1:
                    choice = labels[default.index(1)] if sum(default) else "Off"
                    if choice in options:
                        defaults[key] = choice
        if defaults:
            props["defaults"] = defaults
        if props:
            result[xid] = (name, props)
    return result


def set_keyboard(values):
    if {"model", "layout", "variant"} & values.keys():
        live = keyboard()
        layout = values.get("layout", live.get("layout"))
        variant = values.get("variant", "" if "layout" in values else live.get("variant", ""))
        model = values.get("model", live.get("model"))
        if not isinstance(layout, str) or layout not in layouts():
            raise ValueError("Select an available keyboard layout.")
        if not isinstance(variant, str) or variant not in variants(layout):
            raise ValueError("Select a variant available for this layout.")
        if "model" in values and (not isinstance(model, str) or model not in models()):
            raise ValueError("Select an available keyboard model.")
        args = ("-model", model) if model else ()
        command("setxkbmap", *args, "-layout", layout, "-variant", variant)
    if "delay" in values or "rate" in values:
        delay, rate = values.get("delay"), values.get("rate")
        if not (isinstance(delay, int) and isinstance(rate, int) and 100 <= delay <= 2000 and 1 <= rate <= 100):
            raise ValueError("Use a repeat delay of 100–2000 ms and a repeat rate of 1–100 per second.")
        command("xset", "r", "rate", str(delay), str(rate))


def set_pointer(xid, available, values):
    for key, value in values.items():
        if key not in available:
            continue
        if key == "profile" or key in METHODS:
            if value not in available.get(f"{key}_options", ()):
                raise ValueError("Choose a setting offered by this device.")
            prop, _, labels, _ = METHODS.get(key, (PROFILE_PROP, PROFILE_AVAILABLE, PROFILES, ""))
            bits = tuple(str(int(label == value)) for label in labels[:available[f"{key}_width"]])
            command("xinput", "set-prop", xid, prop, *bits)
            continue
        if key not in PROPERTIES or key not in available:
            continue
        if key == "speed":
            if not isinstance(value, (float, int)) or not -1 <= value <= 1:
                raise ValueError("Pointer speed must be between -1 and 1.")
        elif value not in (0, 1):
            raise ValueError("Unsupported pointing-device option.")
        command("xinput", "set-prop", xid, PROPERTIES[key], str(value))


def apply_saved_pointer(xid, available, values):
    errors = []
    for key, value in values.items():
        try:
            set_pointer(xid, available, {key: value})
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            errors.append(f"{key}: {exc}")
    return errors


def restore(*, keyboard=True):
    saved = read()
    errors = []
    if keyboard and saved.get("keyboard"):
        try:
            set_keyboard(saved["keyboard"])
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            errors.append(str(exc))
    if saved.get("devices"):
        try:
            for xid, (name, available) in pointers().items():
                values = saved["devices"].get(name)
                if isinstance(values, dict):
                    errors.extend(f"{name}: {error}" for error in apply_saved_pointer(xid, available, values))
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            errors.append(str(exc))
    return errors

def populate(parent, tab):
    canvas = tk.Canvas(tab, highlightthickness=0, bd=0)
    scrollbar = ttk.Scrollbar(tab, command=canvas.yview)
    canvas.configure(yscrollcommand=scrollbar.set)
    scrollbar.pack(side="right", fill="y")
    canvas.pack(side="left", expand=True, fill="both")
    body = tk.Frame(canvas, padx=12, pady=8)
    item = canvas.create_window(0, 0, anchor="nw", window=body)
    body.bind("<Configure>", lambda _: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.bind("<Configure>", lambda e: canvas.itemconfigure(item, width=e.width))
    message = tk.StringVar()
    layout_names = layouts()
    layout_choices = {f"{description} ({code})": code for code, description in layout_names.items()}
    current = keyboard()
    current_label = next((text for text, code in layout_choices.items() if code == current.get("layout")),
                         current.get("layout", "Unavailable"))
    layout = tk.StringVar(value=current_label)
    delay = tk.StringVar(value=str(current.get("delay", "")))
    rate = tk.StringVar(value=str(current.get("rate", "")))
    def section(title):
        holder = tk.Frame(body, bg=theme.BG)
        holder.pack(fill="x", pady=(5, 9))
        theme.section_label(holder, title).pack(fill="x", pady=(0, 5))
        tk.Frame(holder, bg=theme.LINE, height=1).pack(fill="x", pady=(0, 5))
        content = tk.Frame(holder, bg=theme.BG, padx=3)
        content.ace_title = title
        content.pack(fill="x")
        return content

    keys = section("Keyboard")
    keys.columnconfigure(1, weight=1)
    def field(frame, row, text, control):
        tk.Label(frame, text=text, anchor="w").grid(row=row, column=0, sticky="w", padx=(0,8), pady=2)
        control.grid(row=row, column=1, sticky="ew", pady=2)
    model_choices = {f"{description} ({code})": code for code, description in models().items()}
    model = tk.StringVar(value=next((label for label, code in model_choices.items()
                                    if code == current.get("model")), current.get("model", "")))
    field(keys, 0, "Keyboard model", ttk.Combobox(keys, textvariable=model, values=list(model_choices),
                                                 state="readonly" if "layout" in current else "disabled"))
    layout_control = ttk.Combobox(keys, textvariable=layout, values=list(layout_choices),
                                   state="readonly" if "layout" in current else "disabled")
    field(keys, 1, "Regional layout", layout_control)
    variant = tk.StringVar()
    variant_choices = {}
    variant_control = ttk.Combobox(keys, textvariable=variant, state="readonly")
    field(keys, 2, "Layout variant", variant_control)

    def refresh_variants(*_):
        selected = layout_choices.get(layout.get())
        variant_choices.clear()
        variant_choices.update({description: code for code, description in variants(selected).items()})
        variant_control.configure(values=list(variant_choices), state="readonly" if selected else "disabled")
        preferred = current.get("variant", "") if selected == current.get("layout") else ""
        variant.set(next((label for label, code in variant_choices.items() if code == preferred), "Default"))

    layout.trace_add("write", refresh_variants)
    refresh_variants()
    for row, (label, variable, key) in enumerate((("Repeat delay (ms)", delay, "delay"),
                                                  ("Repeat rate (per second)", rate, "rate")), 3):
        field(keys, row, label, ttk.Entry(keys, textvariable=variable,
                                          state="normal" if key in current else "disabled"))
    field(keys, 5, "Try Shift+2 and Shift+'", ttk.Entry(keys))
    presets = tk.Frame(keys)
    presets.grid(row=6, columnspan=2, sticky="ew", pady=(4, 0))

    def choose_keyboard(region, variant_id):
        model.set(next(label for label, code in model_choices.items() if code == "pc105"))
        layout.set(next(label for label, code in layout_choices.items() if code == region))
        variant.set(next(label for label, code in variant_choices.items() if code == variant_id))

    if "pc105" in model_choices.values():
        presets_available = (("UK PC / Surface", "gb", ""), ("US PC", "us", ""),
                             ("UK Mac", "gb", "mac"), ("US Mac", "us", "mac"))
        for index, (label, region, variant_id) in enumerate(presets_available):
            if region in layout_names and variant_id in variants(region):
                theme.secondary_button(presets, text=label,
                                       command=lambda r=region, v=variant_id: choose_keyboard(r, v)).grid(
                                           row=index // 2, column=index % 2, sticky="ew", padx=(0, 4), pady=2)
    tk.Label(keys, text="Apply the layout, then try the keys above.",
             wraplength=460, justify="left").grid(row=7, columnspan=2, sticky="w", pady=4)

    shortcuts = section("Desktop shortcuts")
    for keys_text, action in (
        ("Alt+Tab / Alt+Shift+Tab", "Switch apps forwards or backwards"),
        ("Alt+F4", "Close the active window"),
        ("Windows / Super+Space", "Open Start"),
        ("Super+E / Super+D", "Open Ace Files / show the desktop"),
        ("Super+Left / Super+Right", "Snap the active window"),
    ):
        tk.Label(shortcuts, text=f"{keys_text}  ·  {action}", anchor="w").pack(fill="x")

    box = section("Mouse, touchpad and trackpad")
    populated = {}
    device = tk.StringVar()
    selector = ttk.Combobox(box, textvariable=device, state="readonly")
    selector.pack(fill="x")
    options = tk.Frame(box); options.pack(fill="x")
    variables = {}
    def render_device(*_):
        variables.clear()
        for w in options.winfo_children():
            w.destroy()
        if device.get() not in populated:
            tk.Label(options, text="No configurable libinput pointing device detected.").pack(anchor="w")
            return
        _, _, available = populated[device.get()]
        for key, value in available.items():
            if key == "speed":
                variable = tk.DoubleVar(value=value)
                tk.Label(options, text="Pointer speed").pack(anchor="w")
                tk.Scale(options, from_=-1, to=1, resolution=.05, orient="horizontal",
                         variable=variable).pack(fill="x")
            elif key == "profile" or key in METHODS:
                variable = tk.StringVar(value=value)
                label = METHODS[key][3] if key in METHODS else "Pointer acceleration"
                tk.Label(options, text=label).pack(anchor="w")
                ttk.Combobox(options, textvariable=variable, values=available[f"{key}_options"],
                             state="readonly").pack(fill="x")
            elif key in POINTER_LABELS:
                variable = tk.IntVar(value=value)
                ttk.Checkbutton(options, text=POINTER_LABELS[key], variable=variable).pack(anchor="w")
            else:
                continue
            variables[key] = variable

        def select_values(values, note):
            for key, value in values.items():
                if key in variables:
                    variables[key].set(value)
            message.set(note)

        if "tap" in variables and "speed" in variables:
            trial = {"tap": 1, "speed": -.35}
            if "Flat" in available.get("profile_options", ()):
                trial["profile"] = "Flat"
            theme.secondary_button(options, text="Steady tap preset", command=lambda: select_values(
                trial, "Apply to try slower movement and lighter taps. Compare with a physical press."
            )).pack(anchor="w", pady=3)
        def copy_device_settings():
            _, name, current = populated[device.get()]
            report = [name, f"Kernel {os.uname().release}"]
            keys = {"speed": "Pointer speed", "profile": "Pointer acceleration",
                    **{key: data[3] for key, data in METHODS.items()}, **POINTER_LABELS}
            report.extend(f"{label}: {current[key]}" for key, label in keys.items() if key in current)
            parent.clipboard_clear()
            parent.clipboard_append("\n".join(report))
            message.set("Current device settings copied.")

        theme.secondary_button(options, text="Copy device settings",
                               command=copy_device_settings).pack(anchor="w", pady=3)
        theme.secondary_button(options, text="Discard pointer edits", command=lambda: select_values(
            available, "Unapplied pointer edits discarded."
        )).pack(anchor="w", pady=3)
        if available.get("defaults"):
            theme.secondary_button(options, text="Driver defaults", command=lambda: select_values(
                available["defaults"], "Driver defaults selected. Apply to use them."
            )).pack(anchor="w", pady=3)

    def refresh():
        selected = device.get()
        populated.clear()
        try:
            for xid, (name, available) in pointers().items():
                populated[f"{name} ({xid})"] = (xid, name, available)
        except (OSError, subprocess.SubprocessError) as exc:
            message.set(str(exc))
        selector.configure(values=list(populated), state="readonly" if populated else "disabled")
        device.set(selected if selected in populated else next(iter(populated), ""))
        render_device()

    selector.bind("<<ComboboxSelected>>", render_device)
    def apply_changes():
        try:
            changed = {}
            selected_layout = layout_choices.get(layout.get())
            if selected_layout is not None and selected_layout != current.get("layout"):
                changed["layout"] = selected_layout
            selected_model = model_choices.get(model.get())
            selected_variant = variant_choices.get(variant.get())
            if selected_model and selected_model != current.get("model"):
                changed["model"] = selected_model
            if selected_variant is not None and ("layout" in changed or selected_variant != current.get("variant")):
                changed["variant"] = selected_variant
            if "delay" in current and (delay.get(), rate.get()) != (str(current["delay"]), str(current["rate"])):
                changed.update(delay=int(delay.get()), rate=int(rate.get()))
            saved = read()
            if changed:
                set_keyboard(changed)
                saved.setdefault("keyboard", {}).update(changed)
                write(saved)
                current.update(changed)
            if device.get() in populated:
                xid, name, previous = populated[device.get()]
                changes = {key: var.get() for key, var in variables.items() if var.get() != previous[key]}
                if changes:
                    live = pointers().get(xid)
                    if not live or live[0] != name or changes.keys() - live[1].keys():
                        raise ValueError("The device changed. Refresh the device list.")
                    set_pointer(xid, live[1], changes)
                    saved.setdefault("devices", {}).setdefault(name, {}).update(changes)
                    write(saved)
                    previous.update(changes)
            message.set("Input settings applied.")
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            message.set(str(exc))

    actions = tk.Frame(body)
    actions.pack(fill="x")
    apply = theme.primary_button(actions, text="Apply input settings", command=apply_changes)
    refresh_button = theme.secondary_button(actions, text="Refresh devices", command=refresh)

    def reapply_saved():
        try:
            label = device.get()
            if label not in populated:
                raise ValueError("Refresh devices and select a connected device.")
            xid, name, _ = populated[label]
            live = pointers().get(xid)
            if not live or live[0] != name:
                raise ValueError("The device changed. Refresh the device list.")
            saved = read().get("devices", {}).get(name)
            values = {key: value for key, value in saved.items() if key in live[1]} if isinstance(saved, dict) else {}
            if not values:
                raise ValueError("There are no saved settings for this device.")
            errors = apply_saved_pointer(xid, live[1], values)
            refresh()
            if errors:
                message.set("Could not reapply every setting for " + name + ": " + " ".join(errors))
            else:
                message.set("Saved settings reapplied to " + name + ".")
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            message.set(str(exc))

    restore_button = theme.secondary_button(actions, text="Reapply saved settings", command=reapply_saved)
    restore_button.grid(row=2, column=0, sticky="w", pady=3)
    apply.grid(row=0, column=0, sticky="w", padx=(0, 5))
    refresh_button.grid(row=0, column=1, sticky="w", pady=3)

    def arrange_actions(event):
        fits = event.width >= apply.winfo_reqwidth() + refresh_button.winfo_reqwidth() + 5
        refresh_button.grid_configure(row=0 if fits else 1, column=1 if fits else 0)

    actions.bind("<Configure>", arrange_actions)
    feedback = tk.Label(body, textvariable=message, anchor="w", justify="left")
    feedback.pack(fill="x")
    feedback.bind("<Configure>", lambda event: feedback.configure(wraplength=event.width))
    test = section("Pointer click test")
    test_result = tk.StringVar(value="Place the pointer on the centre mark, then tap or press.")
    target = tk.Canvas(test, height=76, highlightthickness=1, highlightbackground=theme.MUTED,
                       bg=theme.PANEL)
    target.pack(fill="x")
    pressed = None

    def draw_target(event):
        target.delete("all")
        x, y = event.width // 2, event.height // 2
        target.create_oval(x-13, y-13, x+13, y+13, outline=theme.INK)
        target.create_line(x-6, y, x+6, y, fill=theme.INK)
        target.create_line(x, y-6, x, y+6, fill=theme.INK)

    def click_start(event):
        nonlocal pressed
        pressed = (event.x, event.y)

    def click_end(event):
        nonlocal pressed
        if pressed is not None:
            centre_x = target.winfo_width() // 2
            centre_y = target.winfo_height() // 2
            press_offset = round(((pressed[0] - centre_x) ** 2 + (pressed[1] - centre_y) ** 2) ** .5)
            release_offset = round(((event.x - centre_x) ** 2 + (event.y - centre_y) ** 2) ** .5)
            end_x = event.x - pressed[0]
            end_y = event.y - pressed[1]
            pressed = None
            test_result.set(f"From centre: press {press_offset} px, release {release_offset} px. "
                            f"Press to release: {end_x:+d}, {end_y:+d} px.")

    target.bind("<Configure>", draw_target)
    target.bind("<ButtonPress-1>", click_start)
    target.bind("<ButtonRelease-1>", click_end)
    tk.Label(test, textvariable=test_result, anchor="w", justify="left", wraplength=460).pack(fill="x")
    touch = section("Touchscreen")
    touch_layout.settings_controls(parent,touch)
    refresh()
