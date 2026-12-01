"""Ace Store frontend."""
import json
from pathlib import Path
import queue
import shutil
import socket
import subprocess
import threading
import tkinter as tk
from . import dialog, theme as t
from .catalogue import APPS


def open_store(parent):
    existing = getattr(parent, "_ace_store", None)
    if existing is not None and existing.winfo_exists():
        existing.lift()
        existing.focus_set()
        return
    window = tk.Toplevel(parent, bg=t.BG)
    parent._ace_store = window
    window.title("Ace Store")
    window.geometry(f"{min(650, window.winfo_screenwidth()-24)}x{min(425, window.winfo_screenheight()-48)}")
    frame = tk.Frame(window, bg=t.BG, padx=24, pady=20)
    frame.pack(fill="both", expand=True)
    tk.Label(frame, text="ACE STORE", font=(t.PIXEL, 14), bg=t.BG, fg=t.ORANGE).pack(anchor="w")
    tk.Label(frame, text="Apps from the signed Debian archive", font=(t.BODY, 15),
             bg=t.BG, fg=t.MUTED).pack(anchor="w", pady=(8, 14))
    package_service = Path("/run/ace-store.sock").is_socket()
    status = tk.StringVar(value="" if package_service else
                          "Start the persistent desktop or installed VM to manage apps.")
    fields = {}
    responses = queue.Queue()
    active = None

    def refresh():
        for key, (button, remove_button) in fields.items():
            installed = bool(shutil.which(APPS[key][2]))
            button.configure(text="Open" if installed else "Install",
                             state="normal" if active is None and (installed or package_service) else "disabled")
            remove_button.configure(state="normal" if installed and package_service and active is None else "disabled")

    def action(key, removing=False):
        nonlocal active
        name, _, program = APPS[key]
        if shutil.which(program) and not removing:
            try:
                subprocess.Popen([program])
            except OSError as error:
                status.set(str(error))
            return
        if active is not None:
            return
        if removing and not dialog.confirm(window, "Remove app", f"Remove {name} from this desktop?", "Remove"):
            return
        active = key
        status.set(f"{'Removing' if removing else 'Installing'} {name}…")
        refresh()

        def worker():
            try:
                with socket.socket(socket.AF_UNIX) as connection:
                    connection.settimeout(430)
                    connection.connect("/run/ace-store.sock")
                    connection.sendall((json.dumps(["remove" if removing else "install", key]) + "\n").encode())
                    with connection.makefile() as stream:
                        _, message = json.load(stream)
            except (OSError, ValueError) as error:
                message = str(error)
            responses.put(message)

        threading.Thread(target=worker, daemon=True).start()

    for key, (name, description, _) in APPS.items():
        row = tk.Frame(frame, bg=t.PANEL, padx=12, pady=8)
        row.pack(fill="x", pady=3)
        tk.Label(row, text=name, bg=t.PANEL, fg=t.INK, font=(t.BODY, 16)).pack(side="left")
        tk.Label(row, text=description, bg=t.PANEL, fg=t.MUTED,
                 font=(t.BODY, 12)).pack(side="left", padx=12)
        button = tk.Button(row, bg=t.ORANGE, fg=t.BG, width=8,
                           command=lambda item=key: action(item))
        remove_button = tk.Button(row, text="Remove", bg=t.BG, fg=t.INK,
                                  command=lambda item=key: action(item, removing=True))
        remove_button.pack(side="right", padx=(7, 0))
        button.pack(side="right")
        fields[key] = (button, remove_button)
    tk.Label(frame, textvariable=status, wraplength=590, justify="left", bg=t.BG,
             fg=t.CYAN, font=(t.BODY, 12)).pack(anchor="w", pady=10)

    def poll():
        nonlocal active
        if not responses.empty():
            status.set(responses.get())
            active = None
            refresh()
        window.after(150, poll)

    refresh()
    next(iter(fields.values()))[0].focus_set()
    poll()
