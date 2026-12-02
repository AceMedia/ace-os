"""Display and session controls for the Ace desktop."""
import re
import subprocess
import tkinter as tk
from pathlib import Path
from tkinter import ttk
from . import dialog, sound, theme as t


def xrandr(*args):
    return subprocess.run(["xrandr", *args], capture_output=True, text=True, timeout=4, check=True).stdout


def display_modes():
    modes = []
    current = None
    for line in xrandr("--query").splitlines():
        match = re.match(r"^\s+(\d+x\d+)\s+(.*)$", line)
        if match:
            mode, rates = match.groups()
            if mode not in modes:
                modes.append(mode)
            if "*" in rates:
                current = mode
    if not current:
        raise ValueError("Could not detect the current resolution.")
    return current, modes


def remembered_resolution():
    return Path.home() / ".config/ace-os/resolution"


def restore_resolution():
    try:
        saved = remembered_resolution().read_text().strip()
        current, supported = display_modes()
        if saved in supported and saved != current:
            xrandr("-s", saved)
            return True
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return False


def open_settings(parent, persistent=False, page="System"):
    previous = getattr(parent, "_ace_settings", None)
    if previous is not None and previous.winfo_exists():
        previous.ace_show_page(page)
        previous.lift()
        previous.focus_set()
        return
    window = t.app_window(parent)
    parent._ace_settings = window
    window.title("Ace Settings")
    window.geometry(f"{min(680, parent.winfo_screenwidth()-32)}x{min(490, parent.winfo_screenheight()-64)}")
    header = tk.Frame(window, bg=t.PANEL, padx=16, pady=12)
    header.pack(fill="x")
    tk.Label(header, text="ACE SETTINGS", fg=t.ORANGE, bg=t.PANEL,
             font=(t.PIXEL, 12)).pack(anchor="w")
    rule = tk.Canvas(window, height=3, bg=t.BG, borderwidth=0, highlightthickness=0)
    rule.pack(fill="x")

    def draw_rule(_=None):
        rule.configure(bg=t.BG)
        rule.delete("all")
        for x in range(0, rule.winfo_width(), 4):
            y = (x // 4) % 2
            rule.create_rectangle(x, y, x + 2, y + 1, fill=t.INK, outline="")

    rule.bind("<Configure>", draw_rule)
    window.bind("<<AceThemeChanged>>", draw_rule, add="+")
    tabs = ttk.Notebook(window, style="Ace.TNotebook")
    tabs.pack(fill="both", expand=True)
    pages = {}

    def add_tab(name):
        body = tk.Frame(tabs, bg=t.BG, borderwidth=0, highlightthickness=0)
        tabs.add(body, text=name)
        pages[name] = body
        return body

    system = add_tab("System")
    content = add_tab("Display")
    appearance = getattr(parent, "ace_appearance", None)
    if appearance is not None:
        appearance.populate(window, add_tab("Desktop"), add_tab("Taskbar"))
        appearance.open_window_style(window, add_tab("Windows"))
        desktop_widgets = getattr(parent, "ace_widgets", None)
        if desktop_widgets is not None:
            desktop_widgets.populate(add_tab("Widgets"))

    def show_page(name):
        tabs.select(pages.get(name, system))

    window.ace_show_page = show_page
    show_page(page)
    tk.Label(content, text="Display resolution", fg=t.INK, bg=t.BG,
             font=(t.BODY, 22)).pack(anchor="w", pady=(14, 6))
    selected = tk.StringVar()
    status = tk.StringVar()
    picker = ttk.Combobox(content, textvariable=selected, state="readonly", width=22)
    picker.pack(anchor="w")
    timer = None
    pending = None

    def report(error):
        status.set(error.stderr.strip() if isinstance(error, subprocess.CalledProcessError)
                   and error.stderr.strip() else str(error))

    def refresh():
        try:
            current, modes = display_modes()
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            report(error)
            return
        picker["values"] = modes
        selected.set(current)
        apply.configure(state="normal")

    def finish(keep):
        nonlocal pending, timer
        if timer is not None:
            window.after_cancel(timer)
            timer = None
        previous_mode, new_mode = pending
        pending = None
        keep_button.configure(state="disabled")
        revert_button.configure(state="disabled")
        picker.configure(state="readonly")
        try:
            if not keep:
                xrandr("-s", previous_mode)
            elif persistent:
                path = remembered_resolution()
                path.parent.mkdir(parents=True, exist_ok=True)
                temporary = path.with_suffix(".new")
                temporary.write_text(new_mode + "\n")
                temporary.replace(path)
            status.set(f"Kept {new_mode}." if keep else f"Restored {previous_mode}.")
        except (OSError, subprocess.SubprocessError) as error:
            report(error)
        refresh()

    def countdown(remaining):
        nonlocal timer
        if remaining == 0:
            timer = None
            finish(False)
            return
        status.set(f"Keep this resolution? Reverts in {remaining} seconds.")
        timer = window.after(1000, countdown, remaining - 1)

    def change():
        nonlocal pending
        try:
            current, supported = display_modes()
            new = selected.get()
            if new == current or new not in supported:
                return
            xrandr("-s", new)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            report(error)
            return
        pending = (current, new)
        picker.configure(state="disabled")
        apply.configure(state="disabled")
        keep_button.configure(state="normal")
        revert_button.configure(state="normal")
        keep_button.focus_set()
        countdown(15)

    def close():
        if pending is not None:
            finish(False)
        window.destroy()

    def power(action):
        if pending is not None:
            finish(False)
        label = "Restart" if action == "reboot" else "Shut down"
        if not dialog.confirm(window, label, "Save your work in open apps before continuing.", label):
            return
        try:
            subprocess.run(["systemctl", "--no-ask-password", action], text=True, capture_output=True, timeout=5, check=True)
        except (OSError, subprocess.SubprocessError) as error:
            report(error)

    row = tk.Frame(content, bg=t.BG)
    row.pack(anchor="w", pady=10)
    apply = t.primary_button(row, text="Apply", command=change, state="disabled", padx=12)
    keep_button = tk.Button(row, text="Keep", command=lambda: finish(True), state="disabled")
    revert_button = tk.Button(row, text="Revert", command=lambda: finish(False), state="disabled")
    for button in (apply, keep_button, revert_button):
        button.pack(side="left", padx=(0, 8))
    tk.Label(content, textvariable=status, fg=t.CYAN, bg=t.BG, anchor="w",
             font=(t.BODY, 13), wraplength=480).pack(fill="x")
    tk.Label(system, text="Session", fg=t.INK, bg=t.BG, font=(t.BODY, 22)).pack(anchor="w", pady=(22, 6))
    session = tk.Frame(system, bg=t.BG)
    session.pack(anchor="w")
    tk.Button(session, text="Restart", command=lambda: power("reboot")).pack(side="left", padx=(0, 8))
    tk.Button(session, text="Shut down", command=lambda: power("poweroff")).pack(side="left")
    tk.Button(session, text="Sound", command=lambda: sound.open_sound(window)).pack(side="left", padx=8)
    if hasattr(parent, "ace_open_updates"):
        tk.Button(session, text="Updates", command=parent.ace_open_updates).pack(side="left", padx=8)
    window.protocol("WM_DELETE_WINDOW", close)
    window.bind("<Escape>", lambda _: close())
    def enter(_):
        if tabs.select() == str(content):
            finish(True) if pending is not None else change()

    window.bind("<Return>", enter)
    refresh()
    if page == "Display":
        picker.focus_set()
