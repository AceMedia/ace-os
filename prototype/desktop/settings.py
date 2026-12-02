"""Display and session controls for the Ace desktop."""
import re
import subprocess
import tkinter as tk
from pathlib import Path
from tkinter import ttk
from . import input_settings, hardware_profile, dialog, sound, theme as t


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
    tabs = ttk.Notebook(window, style="Settings.Ace.TNotebook")
    tabs.pack(fill="both", expand=True)
    pages = {}
    tab_widths = []

    def add_tab(name):
        body = tk.Frame(tabs, bg=t.BG, borderwidth=0, highlightthickness=0)
        # A transparent centre image sets each native tab's pixel width without
        # replacing Tk's focus, hit testing or keyboard navigation.
        spacer = tk.PhotoImage(master=tabs, width=1, height=1)
        tab_widths.append(spacer)
        tabs.add(body, text=name.upper(), image=spacer, compound="center")
        pages[name] = body
        return body

    system = add_tab("System")
    content = add_tab("Display")
    if Path("/etc/ace-os/install-profile").is_file() or not Path("/run/live/medium").is_mount():
        from . import accounts
        accounts.controls(window, add_tab("Accounts"))
    input_tab = add_tab("Input")
    appearance = getattr(parent, "ace_appearance", None)
    if appearance is not None:
        appearance.populate(window, add_tab("Desktop"), add_tab("Taskbar"))
        appearance.open_window_style(window, add_tab("Windows"))
        desktop_widgets = getattr(parent, "ace_widgets", None)
        if desktop_widgets is not None:
            desktop_widgets.populate(add_tab("Widgets"))

    tab_style = ttk.Style(window)

    def size_tabs(event):
        width, remainder = divmod(event.width, len(tab_widths))
        tab_style.configure("Settings.Ace.TNotebook.Tab",
                            font=(t.PIXEL, -max(6, min(11, (width - 6) // 7))))
        for index, image in enumerate(tab_widths):
            target = max(1, width + (index < remainder))
            if image.width() != target:
                image.configure(width=target)

    tabs.bind("<Configure>", size_tabs)

    def show_page(name):
        tabs.select(pages.get(name, system))

    window.ace_show_page = show_page
    show_page(page)
    def page_controls(page, heading):
        controls = tk.Frame(page, bg=t.BG)
        controls.pack(fill="x", padx=16, pady=14)
        tk.Label(controls, text=heading.upper(), fg=t.INK, bg=t.BG,
                 font=(t.PIXEL, 11), padx=0).pack(anchor="w", pady=(0, 10))
        return controls

    display_controls = page_controls(content, "Display resolution")
    selected = tk.StringVar()
    status = tk.StringVar()
    picker = ttk.Combobox(display_controls, textvariable=selected, state="readonly", width=22)
    picker.pack(fill="x")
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

    row = tk.Frame(display_controls, bg=t.BG)
    row.pack(anchor="w", pady=10)
    apply = t.primary_button(row, text="Apply", command=change, state="disabled", padx=12)
    keep_button = t.secondary_button(row, text="Keep", command=lambda: finish(True), state="disabled")
    revert_button = t.secondary_button(row, text="Revert", command=lambda: finish(False), state="disabled")
    for button in (apply, keep_button, revert_button):
        button.pack(side="left", padx=(0, 8))
    message = tk.Label(display_controls, textvariable=status, fg=t.CYAN, bg=t.BG,
                       anchor="w", justify="left", padx=0, font=(t.BODY, 13))
    message.pack(fill="x")
    message.bind("<Configure>", lambda event: message.configure(wraplength=max(1, event.width)))

    input_settings.populate(parent, input_tab)
    session = page_controls(system, "Session")
    profile = hardware_profile.detect()
    tk.Label(session, text="Boot preference · " + profile.description(), bg=t.BG, fg=t.INK,
             anchor="w", justify="left").pack(fill="x", pady=(0, 8))
    for actions in (
        (("Restart", lambda: power("reboot")), ("Shut down", lambda: power("poweroff"))),
        (("Sound", lambda: sound.open_sound(window)), ("Updates", getattr(parent, "ace_open_updates", None))),
    ):
        group = tk.Frame(session, bg=t.BG)
        group.pack(anchor="w", pady=(0, 8))
        for label, command in actions:
            if command is not None:
                t.secondary_button(group, text=label, command=command).pack(side="left", padx=(0, 8))
    hint = tk.Label(session, text="Drag a titlebar to either side of a screen to tile the window. "
                    "The default shortcuts are Super+Left and Super+Right.",
                    bg=t.BG, fg=t.MUTED, anchor="w", justify="left")
    hint.pack(fill="x", pady=(6, 0))
    hint.bind("<Configure>", lambda event: hint.configure(wraplength=max(1, event.width)))
    window.protocol("WM_DELETE_WINDOW", close)
    window.bind("<Escape>", lambda _: close())
    def enter(event):
        if event.widget == picker and tabs.select() == str(content):
            finish(True) if pending is not None else change()

    window.bind("<Return>", enter)
    refresh()
    if page == "Display":
        picker.focus_set()
