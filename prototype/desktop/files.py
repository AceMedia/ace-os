"""Ace file browser with folder navigation and ordinary file operations."""
from datetime import datetime
import os
from pathlib import Path
import queue
import shutil
import subprocess
import threading
import tkinter as tk
from tkinter import simpledialog, ttk

from . import dialog, theme as t


def open_files(parent, directory=None):
    window = tk.Toplevel(parent, bg=t.BG)
    window.title("Ace Files")
    window.geometry(f"{min(900, window.winfo_screenwidth() - 24)}x"
                    f"{min(560, window.winfo_screenheight() - 72)}")
    location = tk.StringVar()
    status = tk.StringVar()
    hidden = tk.BooleanVar()
    search = tk.StringVar()
    current = directory if directory is not None else Path.home()
    entries = []
    if not hasattr(parent, "_ace_file_clipboard"):
        parent._ace_file_clipboard = []
    clipboard = parent._ace_file_clipboard
    history = []
    history_index = -1
    copied = queue.SimpleQueue()
    copying = False

    def show(directory, select=None, remember=True):
        nonlocal current, entries, history_index
        try:
            directory = directory.resolve(strict=True)
            items = sorted((item for item in directory.iterdir()
                            if hidden.get() or not item.name.startswith(".")),
                           key=lambda item: (not item.is_dir(), item.name.casefold()))
        except (OSError, RuntimeError) as error:
            status.set(str(error))
            return False
        if remember and (history_index < 0 or history[history_index] != directory):
            del history[history_index + 1:]
            history.append(directory)
            history_index = len(history) - 1
        current = directory
        needle = search.get().strip().casefold()
        entries = [item for item in items if needle in item.name.casefold()]
        location.set(str(directory))
        listing.delete(*listing.get_children())
        for index, item in enumerate(entries):
            folder = item.is_dir()
            size = modified = ""
            try:
                details = item.lstat()
                size = "" if folder else size_label(details.st_size)
                modified = datetime.fromtimestamp(details.st_mtime).strftime("%d %b %y  %H:%M")
            except (OSError, ValueError, OverflowError):
                pass
            row = str(index)
            listing.insert("", "end", iid=row, text=item.name,
                           image=folder_icon if folder else file_icon,
                           values=("Folder" if folder else item.suffix.lstrip(".").upper()[:8] or "File", size, modified))
            if item == select:
                listing.selection_set(row)
                listing.focus(row)
                listing.see(row)
        result = f"{len(entries)} {'item' if len(entries) == 1 else 'items'}"
        status.set(result + (f" of {len(items)}" if needle else ""))
        return True

    def history_buttons():
        back.configure(state="normal" if history_index > 0 else "disabled")
        forward.configure(state="normal" if history_index + 1 < len(history) else "disabled")

    def move_in_history(offset):
        nonlocal history_index
        next_index = history_index + offset
        if 0 <= next_index < len(history) and show(history[next_index], remember=False):
            history_index = next_index
        history_buttons()

    def browse(directory):
        show(directory)
        history_buttons()

    def go(event=None):
        directory = Path(location.get()).expanduser()
        browse(directory if directory.is_absolute() else current / directory)

    def selected():
        return [entries[int(index)] for index in listing.selection()]

    def open_selected(event=None):
        if event is not None and event.type == tk.EventType.ButtonPress:
            row = listing.identify_row(event.y)
            if not row or listing.identify_region(event.x, event.y) == "heading":
                return
        choice = selected()
        if not choice:
            return
        item = choice[0]
        if item.is_dir():
            browse(item)
        elif item.is_file():
            try:
                process = subprocess.Popen(["xdg-open", str(item)], stdout=subprocess.DEVNULL,
                                           stderr=subprocess.DEVNULL)
            except OSError as error:
                status.set(str(error))
            else:
                def check():
                    code = process.poll()
                    if code is None:
                        window.after(200, check)
                    elif code:
                        status.set(f"No application opened {item.name}")
                window.after(200, check)

    def ask_name(title, prompt, initial=""):
        name = simpledialog.askstring(title, prompt, initialvalue=initial, parent=window)
        if not name:
            return None
        if name in (".", "..") or "/" in name or "\x00" in name:
            status.set("Enter a single name.")
            return None
        return current / name

    def create_folder(event=None):
        destination = ask_name("New folder", "Folder name")
        if destination is not None:
            try:
                destination.mkdir()
            except OSError as error:
                status.set(str(error))
            else:
                show(current, destination)

    def rename(event=None):
        choice = selected()
        if len(choice) != 1:
            status.set("Select one item to rename.")
            return
        source = choice[0]
        destination = ask_name("Rename", "New name", source.name)
        if destination is None or destination == source:
            return
        try:
            subprocess.run(["mv", "--no-clobber", "--no-target-directory", "--",
                            str(source), str(destination)], check=True, timeout=4)
            if os.path.lexists(source):
                status.set("An item with that name already exists.")
                return
            show(current, destination)
        except (OSError, subprocess.SubprocessError) as error:
            status.set(str(error))

    def trash(event=None):
        choice = selected()
        if not choice or not dialog.confirm(window, "Move to Trash",
                                             f"Move {len(choice)} selected {'item' if len(choice) == 1 else 'items'} to Trash?", "Move to Trash"):
            return
        try:
            result = subprocess.run(["gio", "trash", "--", *map(str, choice)],
                                    capture_output=True, text=True, timeout=15)
        except (OSError, subprocess.SubprocessError) as error:
            status.set(str(error))
            return
        show(current)
        status.set(result.stderr.strip() if result.returncode else f"Moved {len(choice)} {'item' if len(choice) == 1 else 'items'} to Trash.")

    def copy(event=None):
        sources = selected()
        if not sources or any(not item.is_file() or item.is_symlink() for item in sources):
            status.set("Select ordinary files to copy.")
            return
        clipboard[:] = sources
        status.set(f"Ready to paste {len(clipboard)} files.")

    def paste(event=None):
        nonlocal copying
        if copying:
            return
        if not clipboard:
            status.set("Copy one or more files first.")
            return
        sources = tuple(clipboard)
        directory = current
        if any(os.path.lexists(directory / item.name) for item in sources):
            status.set("A file with that name already exists here.")
            return
        copying = True
        paste_button.configure(state="disabled")
        status.set(f"Copying {len(sources)} files…")

        def worker():
            finished = 0
            for source in sources:
                destination = directory / source.name
                try:
                    with source.open("rb") as reader, destination.open("xb") as writer:
                        try:
                            shutil.copyfileobj(reader, writer)
                            writer.flush()
                        except OSError:
                            destination.unlink()
                            raise
                    finished += 1
                except OSError as error:
                    copied.put((finished, error.strerror or str(error), destination))
                    return
            copied.put((finished, None, directory / sources[-1].name))

        threading.Thread(target=worker, daemon=True).start()
        window.after(100, check_copy)

    def check_copy():
        nonlocal copying
        try:
            count, error, destination = copied.get_nowait()
        except queue.Empty:
            window.after(100, check_copy)
            return
        copying = False
        paste_button.configure(state="normal")
        if destination.parent == current:
            show(current, destination)
        status.set(f"Copied {count} {'file' if count == 1 else 'files'}." + (f" {error}" if error else ""))

    def context(event):
        row = listing.identify_row(event.y)
        if listing.identify_region(event.x, event.y) == "heading":
            return "break"
        if row and row not in listing.selection():
            listing.selection_set(row)
            listing.focus(row)
        menu.delete(0, "end")
        if row:
            menu.add_command(label="Open", command=open_selected)
            menu.add_command(label="Rename", command=rename, state="normal" if len(selected()) == 1 else "disabled")
            menu.add_command(label="Copy", command=copy)
            menu.add_command(label="Move to Trash", command=trash)
            menu.add_separator()
        menu.add_command(label="New folder", command=create_folder)
        menu.add_command(label="Paste", command=paste, state="normal" if clipboard and not copying else "disabled")
        menu.add_command(label="Refresh", command=lambda: show(current))
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()
        return "break"

    bar = tk.Frame(window, bg=t.PANEL, padx=12, pady=8)
    bar.pack(fill="x")

    def button(row, title, command):
        control = tk.Button(row, text=title, command=command, bg=t.PANEL, fg=t.INK)
        control.pack(side="left", padx=(0, 6))
        return control

    back = button(bar, "Back", lambda: move_in_history(-1))
    forward = button(bar, "Forward", lambda: move_in_history(1))
    button(bar, "Up", lambda: browse(current.parent))
    button(bar, "Home", lambda: browse(Path.home()))
    address = tk.Entry(bar, textvariable=location, bg=t.BG, fg=t.INK, insertbackground=t.INK)
    address.pack(side="left", fill="x", expand=True)
    address.bind("<Return>", go)
    tools = tk.Frame(window, bg=t.BG, padx=12, pady=6)
    tools.pack(fill="x")
    button(tools, "New folder", create_folder)
    button(tools, "Rename", rename)
    button(tools, "Copy", copy)
    paste_button = button(tools, "Paste", paste)
    button(tools, "Trash", trash)
    options = tk.Frame(window, bg=t.BG, padx=12)
    options.pack(fill="x")
    tk.Label(options, text="Filter", bg=t.BG, fg=t.MUTED).pack(side="left", padx=(0, 6))
    filter_box = tk.Entry(options, textvariable=search)
    filter_box.pack(side="left", fill="x", expand=True)
    tk.Checkbutton(options, text="Hidden files", variable=hidden, command=lambda: show(current),
                   bg=t.BG, activebackground=t.BG, fg=t.INK, activeforeground=t.INK,
                   selectcolor=t.PANEL).pack(side="right", padx=(8, 0))
    scroll = tk.Frame(window, bg=t.BG)
    scroll.pack(fill="both", expand=True, padx=12, pady=8)
    places = tk.Frame(scroll, bg=t.PANEL, padx=8, pady=8)
    places.pack(side="left", fill="y", padx=(0, 8))
    tk.Label(places, text="PLACES", fg=t.MUTED, bg=t.PANEL,
             font=(t.PIXEL, 8)).pack(anchor="w", pady=(0, 8))
    home = Path.home()
    for label, path in (("Home", home), ("Desktop", home / "Desktop"),
                        ("Documents", home / "Documents"), ("Downloads", home / "Downloads"),
                        ("Filesystem", Path("/")), ("Mounted media", Path("/media"))):
        if path.is_dir():
            tk.Button(places, text=label, anchor="w", bg=t.PANEL, fg=t.INK,
                      command=lambda directory=path: browse(directory)).pack(fill="x", pady=2)
    listing = ttk.Treeview(scroll, style="AceFiles.Treeview",
                           columns=("kind", "size", "modified"), selectmode="extended")
    for column, label, width in (("#0", "Name", 245), ("kind", "Kind", 65),
                                  ("size", "Size", 75), ("modified", "Modified", 160)):
        listing.heading(column, text=label, anchor="w")
        listing.column(column, width=width, minwidth=45, stretch=column == "#0", anchor="w")
    folder_icon = entry_icon(listing, True)
    file_icon = entry_icon(listing, False)
    menu = tk.Menu(listing, tearoff=False)
    vertical = tk.Scrollbar(scroll, command=listing.yview)
    vertical.pack(fill="y", side="right")
    listing.configure(yscrollcommand=vertical.set)
    listing.pack(fill="both", expand=True)
    listing.bind("<Button-3>", context)
    listing.bind("<Return>", open_selected)
    listing.bind("<Double-Button-1>", open_selected)
    listing.bind("<Control-c>", copy)
    listing.bind("<Control-v>", paste)
    listing.bind("<F2>", rename)
    listing.bind("<Delete>", trash)
    window.bind("<Alt-Left>", lambda _: move_in_history(-1))
    window.bind("<Alt-Right>", lambda _: move_in_history(1))
    window.bind("<Control-l>", lambda _: (address.focus_set(), address.select_range(0, "end")))
    window.bind("<Control-Shift-N>", create_folder)
    tk.Label(window, textvariable=status, bg=t.BG, fg=t.MUTED,
             wraplength=660, justify="left").pack(anchor="w", padx=12, pady=(0, 8))
    search.trace_add("write", lambda *_: show(current, remember=False))
    window.bind("<Control-f>", lambda _: filter_box.focus_set())
    window.bind("<F5>", lambda _: show(current, remember=False))
    browse(current)
    listing.focus_set()


def size_label(size):
    if size < 1024:
        return f"{size} B"
    for unit in ("KiB", "MiB", "GiB", "TiB"):
        size /= 1024
        if size < 1024 or unit == "TiB":
            return f"{size:.1f} {unit}"


def entry_icon(parent, folder):
    image = tk.PhotoImage(master=parent, width=16, height=16)
    if folder:
        image.put(t.ORANGE, to=(1, 5, 15, 13))
        image.put(t.ORANGE, to=(2, 3, 7, 6))
        image.put(t.PANEL, to=(2, 7, 14, 12))
    else:
        image.put(t.CYAN, to=(4, 2, 12, 14))
        image.put(t.PANEL, to=(5, 3, 11, 13))
        image.put(t.CYAN, to=(6, 6, 10, 7))
        image.put(t.CYAN, to=(6, 9, 10, 10))
    return image
