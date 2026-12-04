"""Power actions for an active Ace desktop session."""
import os
import subprocess
import tkinter as tk
from tkinter import messagebox

from . import dialog, theme as t


LABELS = {"suspend": "Standby", "reboot": "Restart", "poweroff": "Shut down", "signout": "Sign out"}


def can_suspend():
    try:
        reply = subprocess.run(
            ["busctl", "--system", "--timeout=1s", "call", "org.freedesktop.login1",
             "/org/freedesktop/login1", "org.freedesktop.login1.Manager", "CanSuspend"],
            capture_output=True, text=True, timeout=2, check=True)
    except (OSError, subprocess.SubprocessError):
        return False
    return reply.stdout.strip() in {'s "yes"', 's "challenge"'}


def request(parent, action, *, confirm=True):
    label = LABELS[action]
    if confirm and action != "suspend":
        if not dialog.confirm(parent, label, "Save your work in open apps before continuing.", label):
            return False
    try:
        command = (["loginctl", "--no-ask-password", "terminate-session", ""]
                   if action == "signout" else
                   ["systemctl", "--no-ask-password", "--check-inhibitors=yes", "--no-block", action])
        subprocess.run(command, capture_output=True, text=True, check=True, timeout=6)
    except (OSError, subprocess.SubprocessError) as error:
        reason = (getattr(error, "stderr", "") or str(error)).strip()
        messagebox.showerror(label, f"{label} could not start.\n\n{reason[:500]}", parent=parent)
        return False
    return True


def add_controls(parent, heading, after_choice=None):
    header = tk.Frame(parent, bg=t.PANEL)
    header.pack(fill="x")
    tk.Label(header, text=heading, bg=t.PANEL, fg=t.ORANGE,
             font=(t.PIXEL, 11)).pack(side="left")
    actions = tk.Frame(parent, bg=t.PANEL)

    def choose(action):
        root = parent._root()
        actions.pack_forget()
        if after_choice:
            after_choice()
        root.after_idle(lambda: request(root, action))

    def toggle():
        if actions.winfo_manager():
            actions.pack_forget()
            return
        for item in actions.winfo_children():
            item.destroy()
        for action, label in LABELS.items():
            if action == "signout":
                continue
            if action == "suspend" and not can_suspend():
                continue
            t.secondary_button(actions, text=label, command=lambda value=action: choose(value)).pack(
                side="left", padx=(0, 4))
        actions.pack(after=header, fill="x", pady=(0, 4))

    t.secondary_button(header, text="Power", command=toggle).pack(side="right", pady=(0, 4))
    if os.environ.get("XDG_SEAT_PATH"):
        t.secondary_button(header, text=LABELS["signout"], command=lambda: choose("signout")).pack(
            side="right", padx=(0, 4), pady=(0, 4))
