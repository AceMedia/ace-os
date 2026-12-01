"""Ace Store frontend."""
import json
from pathlib import Path
import queue
import shutil
import socket
import subprocess
import threading
import tkinter as tk
from tkinter import filedialog, ttk
import webbrowser
from . import capabilities, dialog, files, theme as t
from .catalogue import APPS


def request(action, key):
    try:
        with socket.socket(socket.AF_UNIX) as connection:
            connection.settimeout(660)
            connection.connect("/run/ace-store.sock")
            connection.sendall((json.dumps([action, key]) + "\n").encode())
            with connection.makefile() as stream:
                return json.load(stream)
    except (OSError, ValueError) as error:
        return False, str(error)


def open_store(parent):
    existing = getattr(parent, "_ace_store", None)
    if existing is not None and existing.winfo_exists():
        existing.lift()
        existing.focus_set()
        return
    window = t.app_window(parent)
    parent._ace_store = window
    window.title("Ace Store")
    window.geometry(f"{min(780, window.winfo_screenwidth()-24)}x{min(535, window.winfo_screenheight()-48)}")
    frame = tk.Frame(window, bg=t.BG)
    frame.pack(fill="both", expand=True)
    tk.Label(frame, text="ACE STORE", font=(t.PIXEL, 14), bg=t.BG, fg=t.ORANGE).pack(anchor="w")
    tk.Label(frame, text="Discover apps and games", font=(t.BODY, 15),
             bg=t.BG, fg=t.MUTED).pack(anchor="w", pady=(8, 14))
    featured = tk.Frame(frame, bg=t.PANEL, padx=16, pady=12)
    featured.pack(fill="x", pady=(0, 10))
    tk.Label(featured, text="BUILT FOR ACE", bg=t.PANEL, fg=t.CYAN,
             font=(t.PIXEL, 11)).pack(anchor="w")
    tk.Button(featured, text="Ace Files", command=lambda: files.open_files(parent)).pack(side="left", pady=(6, 0))
    tk.Button(featured, text="Python & device support",
              command=lambda: capabilities.open_status(parent)).pack(side="left", padx=8, pady=(6, 0))

    filters = tk.Frame(frame, bg=t.BG, pady=7)
    filters.pack(fill="x")
    query = tk.StringVar()
    category = tk.StringVar(value="All apps")
    tk.Label(filters, text="Search apps", bg=t.BG, fg=t.INK).pack(side="left", padx=(8, 6))
    search = tk.Entry(filters, textvariable=query, bg=t.PANEL, fg=t.INK, insertbackground=t.INK)
    search.pack(side="left", fill="x", expand=True, ipady=4)
    ttk.Combobox(filters, textvariable=category, values=("All apps", "Games"),
                 state="readonly", width=11).pack(side="left", padx=8)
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
                args = [program]
                if key == "mpv":
                    path = filedialog.askopenfilename(parent=window, title="Open media in mpv")
                    if not path:
                        return
                    args.extend(("--", path))
                subprocess.Popen(args)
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
            _, message = request("remove" if removing else "install", key)
            responses.put(message)

        threading.Thread(target=worker, daemon=True).start()

    def open_vivaldi():
        if not webbrowser.open("https://vivaldi.com/download/"):
            status.set("Open vivaldi.com/download in a browser to get the official Linux installer.")

    tk.Button(frame, text="Vivaldi Browser · Official download", command=open_vivaldi).pack(anchor="w", pady=(0, 6))
    viewport = tk.Frame(frame, bg=t.BG)
    viewport.pack(fill="both", expand=True)
    canvas = tk.Canvas(viewport, bg=t.BG, highlightthickness=0)
    scrollbar = ttk.Scrollbar(viewport, orient="vertical", command=canvas.yview)
    scrollbar.pack(side="right", fill="y")
    canvas.pack(side="left", fill="both", expand=True)
    canvas.configure(yscrollcommand=scrollbar.set)
    rows = tk.Frame(canvas, bg=t.BG)
    rows_id = canvas.create_window(0, 0, window=rows, anchor="nw")
    rows.bind("<Configure>", lambda _: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.bind("<Configure>", lambda event: canvas.itemconfigure(rows_id, width=event.width))

    cards = {}
    empty = tk.Label(rows, text="No apps match your search.", bg=t.BG, fg=t.MUTED, pady=16)
    games = {"supertuxkart", "wesnoth"}
    for key, (name, description, _) in APPS.items():
        row = tk.Frame(rows, bg=t.PANEL, padx=12, pady=8)
        cards[key] = row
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

    def filter_apps(*_):
        terms = query.get().casefold().split()
        empty.pack_forget()
        count = 0
        for key, row in cards.items():
            row.pack_forget()
            name, description, _ = APPS[key]
            haystack = f"{key} {name} {description}".casefold()
            if (category.get() != "Games" or key in games) and all(term in haystack for term in terms):
                row.pack(fill="x", pady=3)
                count += 1
        if not count:
            empty.pack()
        canvas.yview_moveto(0)

    query.trace_add("write", filter_apps)
    category.trace_add("write", filter_apps)
    filter_apps()

    def poll():
        nonlocal active
        if not responses.empty():
            status.set(responses.get())
            active = None
            refresh()
        window.after(150, poll)

    refresh()
    poll()
