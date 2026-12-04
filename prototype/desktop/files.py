"""Ace file browser with folder navigation and ordinary file operations."""
from datetime import datetime
import os
from pathlib import Path
import queue
import re
import subprocess
import stat
import threading
import tkinter as tk
from tkinter import simpledialog, ttk

from . import dialog, file_preview, theme as t


def copy_file(source, destination, cancelled, report):
    """Copy one ordinary file without overwriting an existing destination."""
    descriptor = os.open(source, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(descriptor, "rb") as reader:
        if not stat.S_ISREG(os.fstat(reader.fileno()).st_mode):
            raise OSError("The copy source is no longer an ordinary file.")
        copy_open_file(reader, destination, cancelled, report)


def copy_open_file(reader, destination, cancelled, report):
    writing = False
    try:
        with destination.open("xb") as writer:
            writing = True
            while not cancelled.is_set():
                chunk = reader.read(1024 * 1024)
                if not chunk:
                    return
                writer.write(chunk)
                report(len(chunk))
            raise InterruptedError("Copy cancelled.")
    except OSError:
        if writing:
            destination.unlink(missing_ok=True)
        raise


def name_key(path):
    name = path.name.casefold()
    parts = re.split(r"([0-9]+)", name)
    return [int(part) if i % 2 else part for i, part in enumerate(parts)], name, path.name


def open_files(parent, directory=None):
    window = t.app_window(parent)
    window.title("Ace Files")
    window.geometry(f"{min(960, window.winfo_screenwidth() - 24)}x"
                    f"{min(580, window.winfo_screenheight() - 72)}")
    location = tk.StringVar()
    status = tk.StringVar()
    selection_info = tk.StringVar()
    hidden = tk.BooleanVar()
    search = tk.StringVar()
    current = directory if directory is not None else Path.home()
    entries = []
    snapshot = []
    entry_sizes = []
    displayed = None
    if not hasattr(parent, "_ace_file_clipboard"):
        parent._ace_file_clipboard = []
    clipboard = parent._ace_file_clipboard
    history = []
    history_index = -1
    copied = queue.SimpleQueue()
    copying = False
    cancel_copy = threading.Event()
    copy_progress = None
    place_controls = {}
    order = "#0"
    descending = False
    last_rename = None

    def show(directory, select=None, remember=True, focused=None):
        nonlocal current, history_index, displayed
        try:
            directory = directory.resolve(strict=True)
            items = [item for item in directory.iterdir() if hidden.get() or not item.name.startswith(".")]
        except (OSError, RuntimeError) as error:
            status.set(str(error))
            return False
        if remember and (history_index < 0 or history[history_index] != directory):
            del history[history_index + 1:]
            history.append(directory)
            history_index = len(history) - 1
        if current != directory or displayed is None:
            for path, control in place_controls.items():
                control.configure(bg=t.LINE if path == directory else t.PANEL,
                                  fg=t.CYAN if path == directory else t.INK)
            update_path(directory)
            displayed = directory
        current = directory
        location.set(str(directory))
        snapshot.clear()
        for item in items:
            size, modified, date = 0, 0, ""
            folder = False
            try:
                details = item.lstat()
                folder = stat.S_ISDIR(details.st_mode) or (stat.S_ISLNK(details.st_mode) and item.is_dir())
                size, modified = details.st_size, details.st_mtime
                date = datetime.fromtimestamp(modified).strftime("%d %b %y  %H:%M")
            except (OSError, ValueError, OverflowError):
                pass
            kind = "Folder" if folder else item.suffix.lstrip(".").upper()[:8] or "File"
            snapshot.append((item, folder, kind, size, modified, date, name_key(item)))
        render(select, focused)
        return True

    def render(select=None, focused=None):
        nonlocal entries, entry_sizes
        needle = search.get().strip().casefold()
        rows = [row for row in snapshot if needle in row[0].name.casefold()]
        selection_info.set("")
        listing.delete(*listing.get_children())
        sort_keys = {"#0": lambda row: row[6], "kind": lambda row: row[2],
                     "size": lambda row: row[3], "modified": lambda row: row[4]}
        rows.sort(key=sort_keys[order], reverse=descending)
        rows.sort(key=lambda row: not row[1])
        entries = [row[0] for row in rows]
        entry_sizes = [None if row[1] else row[3] for row in rows]
        selection = {select} if isinstance(select, Path) else set(select or ())
        first_selected = None
        for index, (item, folder, kind, size, _, date, _) in enumerate(rows):
            row = str(index)
            listing.insert("", "end", iid=row, text=item.name,
                           image=folder_icon if folder else file_icon,
                           values=(kind, "" if folder else size_label(size), date))
            if item in selection:
                listing.selection_add(row)
                if first_selected is None or item == focused:
                    first_selected = row
        if first_selected is not None:
            listing.focus(first_selected)
            listing.see(first_selected)
        result = f"{len(entries)} {'item' if len(entries) == 1 else 'items'}"
        status.set(result + (f" of {len(snapshot)}" if needle else ""))

    def update_results(*_):
        focus = listing.focus()
        render(selected(), focused=entries[int(focus)] if focus else None)

    def refresh_view(_event=None):
        focus = listing.focus()
        show(current, select=selected(), remember=False, focused=entries[int(focus)] if focus else None)

    def sort_by(column):
        nonlocal order, descending
        descending = not descending if order == column else False
        order = column
        for key, title, _ in columns:
            marker = (" ▾" if descending else " ▴") if key == order else ""
            listing.heading(key, text=title + marker)
        update_results()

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
        success = show(directory)
        history_buttons()
        return success

    def go(event=None):
        directory = Path(location.get()).expanduser()
        if browse(directory if directory.is_absolute() else current / directory):
            close_path()

    def selected():
        return [entries[int(index)] for index in listing.selection()]

    def new_window(event=None, *, current_folder=False):
        choice = [] if current_folder else selected()
        if choice and (len(choice) != 1 or not choice[0].is_dir()):
            status.set("Select one folder to open in a new window.")
        else:
            open_files(parent, choice[0] if choice else current)
        return "break"

    def preview_selected(event=None):
        choice = selected()
        if len(choice) != 1:
            return "break"
        item = choice[0]
        try:
            details = item.lstat()
        except OSError as error:
            status.set(str(error))
            return "break"

        def read(limit):
            descriptor = os.open(item, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
            with os.fdopen(descriptor, "rb") as stream:
                if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                    raise ValueError("This item has no built-in preview.")
                return stream.read(limit)

        if stat.S_ISREG(details.st_mode) and file_preview.archive_suffix(item):
            open_selected()
        else:
            kind = "Folder" if stat.S_ISDIR(details.st_mode) else "Link" if item.is_symlink() else "File"
            file_preview.preview(window, item.name, details.st_size,
                                 read if stat.S_ISREG(details.st_mode) else None, kind)
        return "break"

    def open_selected(event=None):
        if event is not None and event.type in (tk.EventType.ButtonPress, tk.EventType.ButtonRelease):
            row = listing.identify_row(event.y)
            if not row or listing.identify_region(event.x, event.y) not in ("tree", "cell"):
                return "break"
            item = entries[int(row)]
        else:
            choice = selected()
            if not choice:
                return
            focused = listing.focus()
            item = entries[int(focused)] if focused in listing.selection() else choice[0]
        if item.is_dir():
            browse(item)
        elif item.is_file():
            if file_preview.archive_suffix(item):
                try:
                    file_preview.browse_archive(window, item)
                except file_preview.ARCHIVE_ERRORS as error:
                    status.set(str(error))
                return "break"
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

    def forget_rename():
        nonlocal last_rename
        if last_rename is not None:
            os.close(last_rename[2])
            last_rename = None

    def move_name(source, destination):
        subprocess.run(["mv", "--no-clobber", "--no-target-directory", "--",
                        str(source), str(destination)], check=True, timeout=4)
        if os.path.lexists(source):
            raise FileExistsError("An item with that name already exists.")

    def rename(event=None):
        nonlocal last_rename
        choice = selected()
        if len(choice) != 1:
            status.set("Select one item to rename.")
            return
        source = choice[0]
        destination = ask_name("Rename", "New name", source.name)
        if destination is None or destination == source:
            return
        handle = None
        try:
            # Pin the item, including a symlink itself, until its rename is undone.
            # An unlinked item's inode cannot be recycled while this handle exists.
            handle = os.open(source, os.O_PATH | os.O_NOFOLLOW)
            move_name(source, destination)
            forget_rename()
            last_rename = (source, destination, handle)
            handle = None
            show(current, destination)
            status.set(f"Renamed to {destination.name}. Press Ctrl+Z to undo.")
        except (OSError, subprocess.SubprocessError) as error:
            status.set(str(error))
        finally:
            if handle is not None:
                os.close(handle)

    def undo(event=None):
        if last_rename is None:
            status.set("There is no rename to undo.")
            return "break"
        original, renamed, handle = last_rename
        try:
            if not os.path.samestat(os.fstat(handle), renamed.lstat()):
                raise FileNotFoundError
            move_name(renamed, original)
        except FileNotFoundError:
            forget_rename()
            status.set("The renamed item has moved or been replaced.")
        except (OSError, subprocess.SubprocessError) as error:
            status.set(str(error))
        else:
            forget_rename()
            if current == original.parent:
                show(current, original)
            status.set(f"Restored the name {original.name}.")
        return "break"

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

    def paste(event=None, *, directory=None):
        nonlocal copying, copy_progress
        if copying:
            return
        if not clipboard:
            status.set("Copy one or more files first.")
            return
        sources = tuple(clipboard)
        directory = current if directory is None else directory
        if any(os.path.lexists(directory / item.name) for item in sources):
            status.set("A file with that name already exists here.")
            return
        copying = True
        cancel_copy.clear()
        copy_progress = None
        paste_button.configure(state="disabled")
        cancel_button.configure(state="normal")
        status.set(f"Starting copy of {len(sources)} files…")

        def worker():
            nonlocal copy_progress
            finished = transferred = 0
            destination = directory / sources[0].name
            try:
                total = sum(source.stat().st_size for source in sources)

                def progress(amount):
                    nonlocal transferred
                    transferred += amount
                    copy_progress = finished, transferred, total

                for source in sources:
                    if cancel_copy.is_set():
                        raise InterruptedError("Copy cancelled.")
                    target = directory / source.name
                    copy_file(source, target, cancel_copy, progress)
                    destination = target
                    finished += 1
                    copy_progress = finished, transferred, total
            except OSError as error:
                copied.put((finished, error.strerror or str(error), destination))
            else:
                copied.put((finished, None, destination))

        threading.Thread(target=worker, name="ace-file-copy", daemon=True).start()
        window.after(100, check_copy)

    def paste_into(_event=None):
        choice = selected()
        if len(choice) != 1 or not choice[0].is_dir():
            status.set("Select one folder to paste files into.")
            return "break"
        paste(directory=choice[0])
        return "break"

    def check_copy():
        nonlocal copying
        try:
            count, error, destination = copied.get_nowait()
        except queue.Empty:
            if copy_progress is not None:
                count, transferred, total = copy_progress
                if not cancel_copy.is_set():
                    status.set(f"Copying · {count} complete · {size_label(transferred)} / {size_label(total)}")
            window.after(100, check_copy)
            return
        copying = False
        paste_button.configure(state="normal")
        cancel_button.configure(state="disabled")
        if destination.parent == current:
            show(current, destination)
        status.set(f"Copied {count} {'file' if count == 1 else 'files'}." + (f" {error}" if error else ""))

    def stop_copy():
        cancel_copy.set()
        cancel_button.configure(state="disabled")
        status.set("Cancelling copy…")

    def close():
        cancel_copy.set()
        window.destroy()

    window.protocol("WM_DELETE_WINDOW", close)
    window.bind("<Destroy>", lambda event: forget_rename() if event.widget is window else None, add="+")

    def copy_path():
        values = selected()
        if values:
            window.clipboard_clear()
            window.clipboard_append("\n".join(map(str, values)))
            status.set("Path copied." if len(values) == 1 else f"Copied {len(values)} paths.")

    def copy_folder_path():
        window.clipboard_clear()
        window.clipboard_append(str(current))
        status.set("Folder path copied.")
        return "break"

    def copy_names():
        names = [item.name for item in selected()]
        if names:
            window.clipboard_clear()
            window.clipboard_append("\n".join(names))
            status.set("Name copied." if len(names) == 1 else f"Copied {len(names)} names.")

    def open_terminal(*, current_folder=False):
        choice = [] if current_folder else selected()
        directory = choice[0] if len(choice) == 1 and choice[0].is_dir() else current
        try:
            subprocess.Popen(["ace-terminal"], cwd=directory)
        except OSError as error:
            status.set(str(error))
        return "break"

    def select_all(event=None):
        listing.selection_set(listing.get_children())
        return "break"

    def properties(_event=None):
        choice = selected()
        if len(choice) != 1:
            status.set("Select one item to see its properties.")
            return "break"
        item = choice[0]
        try:
            info = item.lstat()
            link = item.readlink() if stat.S_ISLNK(info.st_mode) else None
        except OSError as error:
            status.set(str(error))
            return "break"
        details = t.app_window(window)
        details.title("File properties")
        details.transient(window)
        t.accent_rule(details).pack(fill="x")
        body = tk.Frame(details, bg=t.BG, padx=14, pady=10)
        body.pack(fill="both", expand=True)
        body.columnconfigure(1, weight=1)
        kind = "Symbolic link" if link is not None else "Folder" if stat.S_ISDIR(info.st_mode) else "File"
        rows = [("Name", item.name), ("Type", kind), ("Path", str(item)),
                ("Modified", datetime.fromtimestamp(info.st_mtime).strftime("%d %b %Y  %H:%M"))]
        if stat.S_ISREG(info.st_mode):
            rows.append(("Size", f"{size_label(info.st_size)} ({info.st_size:,} bytes)"))
        if link is not None:
            rows.append(("Link target", str(link)))
        for index, (label, value) in enumerate(rows):
            t.section_label(body, label).grid(row=index, column=0, sticky="w", padx=(0, 10), pady=4)
            field = ttk.Entry(body, width=36)
            field.insert(0, value)
            field.configure(state="readonly")
            field.grid(row=index, column=1, sticky="ew", pady=4)
        details.bind("<Escape>", lambda _: details.destroy())
        return "break"

    def context(event):
        if listing.identify_region(event.x, event.y) == "heading":
            return "break"
        return post_context(listing.identify_row(event.y), event.x_root, event.y_root)

    def keyboard_context(_event):
        row = listing.focus()
        if row:
            listing.see(row)
            listing.update_idletasks()
        bounds = listing.bbox(row) if row else ()
        x, y = (bounds[0] + 8, bounds[1] + bounds[3]) if bounds else (8, 24)
        return post_context(row, listing.winfo_rootx() + x, listing.winfo_rooty() + y)

    def post_context(row, x, y):
        if row and row not in listing.selection():
            listing.selection_set(row)
            listing.focus(row)
        menu.delete(0, "end")
        if row:
            menu.add_command(label="Open", command=open_selected)
            if len(selected()) == 1 and selected()[0].is_dir():
                menu.add_command(label="Open folder in new window", accelerator="Ctrl+Enter", command=new_window)
            menu.add_command(label="Quick preview", accelerator="Space", command=preview_selected,
                             state="normal" if len(selected()) == 1 else "disabled")
            menu.add_command(label="Properties", accelerator="Alt+Enter", command=properties,
                             state="normal" if len(selected()) == 1 else "disabled")
            menu.add_command(label="Rename", command=rename, state="normal" if len(selected()) == 1 else "disabled")
            menu.add_command(label="Copy files", command=copy,
                             state="normal" if all(item.is_file() and not item.is_symlink() for item in selected()) else "disabled")
            menu.add_command(label="Copy path", command=copy_path)
            menu.add_command(label="Copy name" if len(selected()) == 1 else "Copy names", command=copy_names)
            if len(selected()) == 1 and selected()[0].is_dir():
                menu.add_command(label="Open terminal here", command=open_terminal)
                menu.add_command(label="Paste into folder", accelerator="Ctrl+Shift+V", command=paste_into,
                                 state="normal" if clipboard and not copying else "disabled")
            menu.add_command(label="Move to Trash", command=trash)
            menu.add_separator()
        if not row:
            menu.add_command(label="Copy folder path", command=copy_folder_path)
            menu.add_command(label="Open terminal here", command=lambda: open_terminal(current_folder=True))
            menu.add_command(label="Open this folder in new window", accelerator="Ctrl+N",
                             command=lambda: new_window(current_folder=True))
        menu.add_command(label="Undo rename", accelerator="Ctrl+Z", command=undo,
                         state="normal" if last_rename else "disabled")
        menu.add_command(label="New folder", command=create_folder)
        menu.add_command(label="Paste", command=paste, state="normal" if clipboard and not copying else "disabled")
        menu.add_command(label="Refresh", command=lambda: show(current))
        try:
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()
        return "break"

    t.accent_rule(window).pack(fill="x")
    bar = tk.Frame(window, bg=t.PANEL, padx=8, pady=5)
    bar.pack(fill="x")
    icons = window.ace_file_icons = {}

    def recolour_icons(_):
        for glyph, image in icons.items():
            file_control_icon(window, glyph, image)

    window.bind("<<AceThemeChanged>>", recolour_icons, add="+")

    def button(row, title, command, glyph=None, icon_only=False):
        options = {}
        if glyph:
            if glyph not in icons:
                icons[glyph] = file_control_icon(window, glyph)
            options = {"image": icons[glyph], "compound": "none" if icon_only else "left"}
        control = t.secondary_button(row, text=title, command=command, padx=6, pady=4, **options)
        control.pack(side="left", fill="y", padx=3)
        return control

    back = button(bar, "Back", lambda: move_in_history(-1), "back", True)
    forward = button(bar, "Forward", lambda: move_in_history(1), "forward", True)
    button(bar, "Parent folder", lambda: browse(current.parent), "up", True)
    path_view = tk.Frame(bar, bg=t.PANEL)
    path_view.pack(side="left", fill="x", expand=True, padx=6)
    crumbs = tk.Frame(path_view, bg=t.PANEL)
    crumbs.pack(side="left", fill="x", expand=True)
    edit_button = button(bar, "Edit path", lambda: edit_path(), "path")
    edit_button.pack_forget()
    edit_button.pack(side="right", fill="y", padx=3, before=path_view)
    address = ttk.Entry(path_view, textvariable=location)
    rendered_path = None

    def edit_path():
        crumbs.pack_forget()
        address.pack(fill="x", expand=True)
        address.focus_set()
        address.select_range(0, "end")

    def close_path(event=None):
        location.set(str(current))
        address.pack_forget()
        crumbs.pack(fill="x", expand=True)
        listing.focus_set()

    def update_path(directory):
        nonlocal rendered_path
        capacity = max(2, path_view.winfo_width() // 108)
        key = (directory, capacity)
        if rendered_path == key:
            return
        rendered_path = key
        for child in crumbs.winfo_children():
            child.destroy()
        home = Path.home()
        chain = list(reversed(directory.parents)) + [directory]
        if home in chain:
            chain = chain[chain.index(home):]

        def label(path):
            return "Home" if path == home else path.name or "Filesystem"

        visible = chain
        hidden_ancestors = ()
        if len(chain) > capacity:
            visible = [chain[0], *chain[-(capacity - 1):]]
            hidden_ancestors = chain[1:len(chain) - capacity + 1]
        for index, path in enumerate(visible):
            if index:
                tk.Label(crumbs, text="›", bg=t.PANEL, fg=t.CYAN, padx=2).pack(side="left")
            if hidden_ancestors and index == 1:
                overflow = tk.Menubutton(crumbs, text="…", bg=t.PANEL, fg=t.INK, relief="flat")
                menu = tk.Menu(overflow, tearoff=False)
                overflow.configure(menu=menu)
                for ancestor in hidden_ancestors:
                    menu.add_command(label=label(ancestor), command=lambda target=ancestor: browse(target))
                overflow.pack(side="left")
                tk.Label(crumbs, text="›", bg=t.PANEL, fg=t.CYAN, padx=2).pack(side="left")
            name = label(path)
            control = tk.Button(crumbs, text=name if len(name) < 15 else name[:13] + "…",
                                bg=t.LINE if path == directory else t.PANEL,
                                fg=t.INK if path == directory else t.MUTED, padx=4,
                                relief="flat", command=lambda target=path: browse(target))
            control.pack(side="left", padx=(0, 1))

    path_view.bind("<Configure>", lambda _: update_path(current))
    address.bind("<Return>", go)
    address.bind("<Escape>", close_path)
    tk.Frame(window, bg=t.LINE, height=1).pack(fill="x")
    tools = tk.Frame(window, bg=t.PANEL, padx=8, pady=4)
    tools.pack(fill="x")
    new_folder_button = button(tools, "New folder", create_folder, "add")
    rename_button = button(tools, "Rename", rename, "path")
    copy_button = button(tools, "Copy", copy, "copy")
    paste_button = button(tools, "Paste", paste, "paste")
    trash_button = button(tools, "Trash", trash, "trash")
    cancel_button = button(tools, "Cancel copy", stop_copy)
    tool_controls = (new_folder_button, rename_button, copy_button, paste_button,
                     trash_button, cancel_button)
    for control in tool_controls:
        control.pack_forget()
    for column, control in enumerate(tool_controls):
        control.grid(row=0, column=column, sticky="w", padx=3, pady=2)

    def arrange_tools(event):
        widths = [control.winfo_reqwidth() + 6 for control in tool_controls]
        available = event.width - 16
        columns = len(widths)
        while columns > 1 and sum(max(widths[index::columns]) for index in range(columns)) > available:
            columns -= 1
        for index, control in enumerate(tool_controls):
            row, column = divmod(index, columns)
            control.grid_configure(row=row, column=column)

    tools.bind("<Configure>", arrange_tools)
    cancel_button.configure(state="disabled")
    tk.Frame(window, bg=t.LINE, height=1).pack(fill="x")
    options = tk.Frame(window, bg=t.BG, padx=6, pady=4)
    options.pack(fill="x")
    t.section_label(options, "Filter folder", t.MUTED).pack(side="left", padx=(0, 8))
    hidden_toggle = ttk.Checkbutton(options, text="Hidden files", variable=hidden, command=refresh_view)
    hidden_toggle.pack(side="right", padx=(8, 0))
    filter_box = ttk.Entry(options, textvariable=search)
    filter_box.pack(side="left", fill="x", expand=True)
    t.secondary_button(options, text="Clear", command=lambda: search.set(""), padx=6, pady=3).pack(side="left", padx=(4, 0))
    filter_box.bind("<Escape>", lambda _: search.set(""))
    tk.Frame(window, bg=t.LINE, height=1).pack(fill="x")
    footer = tk.Frame(window, bg=t.PANEL)
    footer.pack(side="bottom", fill="x")
    tk.Label(footer, textvariable=status, bg=t.PANEL, fg=t.MUTED,
             justify="left", padx=12, pady=5).pack(side="left")
    tk.Label(footer, textvariable=selection_info, bg=t.PANEL, fg=t.CYAN,
             padx=12, pady=5).pack(side="right")
    tk.Frame(window, bg=t.LINE, height=1).pack(side="bottom", fill="x")
    scroll = tk.Frame(window, bg=t.BG)
    scroll.pack(fill="both", expand=True)
    places = tk.Frame(scroll, bg=t.PANEL, pady=5)
    places.pack(side="left", fill="y")
    tk.Frame(scroll, width=1, bg=t.LINE).pack(side="left", fill="y")
    t.section_label(places, "Places", t.MUTED).pack(anchor="w", padx=8, pady=(0, 5))
    def place_button(frame, label, path):
        glyph = "home" if path == Path.home() else "drive" if path == Path("/") or "media" in path.parts else "folder"
        if glyph not in icons:
            icons[glyph] = file_control_icon(window, glyph)
        control = tk.Button(frame, text=label, image=icons[glyph], compound="left",
                            anchor="w", bg=t.PANEL, fg=t.INK, relief="flat", padx=8, pady=4,
                            command=lambda: browse(path))
        control.pack(fill="x")
        place_controls[path] = control

    home = Path.home()
    for label, path in (("Home", home), ("Desktop", home / "Desktop"),
                        ("Documents", home / "Documents"), ("Downloads", home / "Downloads"),
                        ("Pictures", home / "Pictures"), ("Music", home / "Music")):
        if path.is_dir():
            place_button(places, label, path)
    t.section_label(places, "Devices", t.MUTED).pack(anchor="w", padx=8, pady=(10, 5))
    place_button(places, "Filesystem", Path("/"))
    for media in (Path("/media"), Path("/run/media") / home.name):
        if media.is_dir():
            place_button(places, "Mounted media" if media == Path("/media") else "Removable media", media)
    listing = ttk.Treeview(scroll, style="AceFiles.Treeview",
                           columns=("kind", "size", "modified"), selectmode="extended")
    columns = (("#0", "Name", 245), ("kind", "Kind", 68), ("size", "Size", 76),
               ("modified", "Modified", 160))
    for column, label, width in columns:
        listing.heading(column, text=label + (" ▴" if column == order else ""), anchor="w",
                        command=lambda key=column: sort_by(key))
    def fit_columns(event):
        visible = ("kind", "size", "modified") if event.width >= 535 else ("size",)
        if tuple(listing["displaycolumns"]) != visible:
            listing.configure(displaycolumns=visible)

    listing.bind("<Configure>", fit_columns)
    for column, label, width in columns:
        listing.column(column, width=width, minwidth=45, stretch=column == "#0", anchor="w")
    folder_icon = entry_icon(listing, True)
    file_icon = entry_icon(listing, False)
    menu = tk.Menu(listing, tearoff=False)
    vertical = ttk.Scrollbar(scroll, command=listing.yview)
    vertical.pack(fill="y", side="right")
    listing.configure(yscrollcommand=vertical.set)
    listing.pack(fill="both", expand=True)
    def selection_changed(event=None):
        choice = selected()
        sizes = [entry_sizes[int(index)] for index in listing.selection()]
        summary = f"{len(choice)} selected" if choice else ""
        if sizes and all(size is not None for size in sizes):
            summary += f" · {size_label(sum(sizes))}"
        selection_info.set(summary)
        rename_button.configure(state="normal" if len(choice) == 1 else "disabled")
        trash_button.configure(state="normal" if choice else "disabled")

    listing.bind("<<TreeviewSelect>>", selection_changed)
    listing.bind("<Button-3>", context)
    listing.bind("<Shift-F10>", keyboard_context)
    listing.bind("<Menu>", keyboard_context)
    listing.bind("<Return>", open_selected)
    listing.bind("<Alt-Return>", properties)
    listing.bind("<Control-Return>", new_window)
    listing.bind("<Control-z>", undo)
    listing.bind("<space>", preview_selected)
    listing.bind("<Double-ButtonRelease-1>", open_selected)
    listing.bind("<Control-a>", select_all)
    listing.bind("<Control-h>", lambda _: hidden_toggle.invoke())
    listing.bind("<Control-Shift-T>", lambda _: open_terminal())
    listing.bind("<Control-c>", copy)
    listing.bind("<Control-v>", paste)
    listing.bind("<Control-Shift-V>", paste_into)
    listing.bind("<F2>", rename)
    listing.bind("<Delete>", trash)
    window.bind("<Alt-Up>", lambda _: browse(current.parent))
    window.bind("<Control-Shift-C>", lambda _: copy_path() if selected() else copy_folder_path())
    window.bind("<Alt-Left>", lambda _: move_in_history(-1))
    window.bind("<Alt-Right>", lambda _: move_in_history(1))
    window.bind("<Control-n>", lambda _: new_window(current_folder=True))
    window.bind("<Control-l>", lambda _: edit_path())
    window.bind("<Control-Shift-N>", create_folder)
    search.trace_add("write", update_results)
    window.bind("<Control-f>", lambda _: filter_box.focus_set())
    window.bind("<F5>", refresh_view)
    browse(current)
    selection_changed()
    listing.focus_set()


def size_label(size):
    if size < 1024:
        return f"{size} B"
    for unit in ("KiB", "MiB", "GiB", "TiB"):
        size /= 1024
        if size < 1024 or unit == "TiB":
            return f"{size:.1f} {unit}"


FILE_CONTROL_PIXELS = {
    "back": ("0001000", "0010000", "0100000", "1111110", "0100000", "0010000", "0001000"),
    "forward": ("0001000", "0000100", "0000010", "0111111", "0000010", "0000100", "0001000"),
    "up": ("0001000", "0011100", "0101010", "1001001", "0001000", "0001000", "0001000"),
    "path": ("0000011", "0000111", "0001110", "0011100", "0111000", "1110000", "1000000"),
    "add": ("1110000", "1111111", "1001001", "1011101", "1001001", "1000001", "1111111"),
    "copy": ("1111100", "1000100", "1011111", "1010001", "1110001", "0010001", "0011111"),
    "paste": ("0011100", "0111110", "1100011", "1000001", "1011101", "1000001", "1111111"),
    "trash": ("0011100", "1111111", "0000000", "0101010", "0101010", "0101010", "0111110"),
    "home": ("0001000", "0011100", "0111110", "1101011", "0100010", "0101010", "0111110"),
    "drive": ("0111110", "0100010", "1000001", "1111111", "1000101", "1000001", "1111111"),
    "folder": ("1110000", "1001111", "1111111", "1000001", "1000001", "1000001", "1111111"),
}


def file_control_icon(parent, key, image=None):
    if image is None:
        image = tk.PhotoImage(master=parent, width=16, height=16)
    image.blank()
    for y, row in enumerate(FILE_CONTROL_PIXELS[key]):
        for x, bit in enumerate(row):
            if bit == "1":
                image.put(t.INK, to=(x * 2 + 1, y * 2 + 1, x * 2 + 3, y * 2 + 3))
    return image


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
