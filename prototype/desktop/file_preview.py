"""Read-only previews and ZIP browsing for Ace Files."""
from base64 import b64encode
from pathlib import PurePosixPath
import stat
import struct
import tkinter as tk
from tkinter import ttk
import zipfile

from . import theme as t

TEXT_LIMIT = 64 * 1024
IMAGE_LIMIT = 8 * 1024 * 1024
IMAGE_SUFFIXES = {".png", ".gif"}


def image_dimensions(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n") and data[12:16] == b"IHDR":
        return struct.unpack(">II", data[16:24])
    if data.startswith((b"GIF87a", b"GIF89a")):
        return struct.unpack("<HH", data[6:10])
    raise ValueError("Unsupported image format.")


def preview(parent, name, size, read=None, kind="File"):
    window = t.app_window(parent)
    window.title(f"Preview · {name}")
    window.transient(parent)
    window.geometry(f"{min(720, parent.winfo_screenwidth()-32)}x{min(480, parent.winfo_screenheight()-80)}")
    header = tk.Frame(window, bg=t.PANEL, padx=16, pady=12)
    header.pack(fill="x")
    tk.Label(header, text=name, bg=t.PANEL, fg=t.INK, font=(t.BODY, 18),
             wraplength=480, justify="left").pack(side="left")
    tk.Button(header, text="Close", command=window.destroy).pack(side="right")
    tk.Frame(window, height=1, bg=t.CYAN).pack(fill="x")
    tk.Label(window, text=f"{kind}  ·  {size:,} bytes", bg=t.BG, fg=t.CYAN,
             padx=16, pady=8).pack(fill="x", anchor="w")
    suffix = PurePosixPath(name).suffix.casefold()
    try:
        if read is not None and suffix in IMAGE_SUFFIXES and size <= IMAGE_LIMIT:
            data = read(IMAGE_LIMIT + 1)
            width, height = image_dimensions(data)
            if len(data) > IMAGE_LIMIT or not (0 < width <= 4096 and 0 < height <= 4096):
                raise ValueError("Image exceeds the preview limit.")
            picture = tk.PhotoImage(master=window, data=b64encode(data))
            factor = max(1, (width + 639) // 640, (height + 319) // 320)
            window.picture = picture.subsample(factor) if factor > 1 else picture
            tk.Label(window, image=window.picture, bg=t.BG).pack(fill="both", expand=True)
        elif read is not None and suffix not in IMAGE_SUFFIXES:
            raw = read(TEXT_LIMIT + 1)
            text = raw[:TEXT_LIMIT].decode("utf-8-sig", errors="replace")
            if "\ufffd" in text or any(ord(char) < 32 and char not in "\r\n\t\f" for char in text):
                raise ValueError("This format has no built-in preview.")
            if len(raw) > TEXT_LIMIT:
                text += "\n\n[Preview limited to the first 64 KiB]"
            pane = tk.Text(window, wrap="word", bg=t.BG, fg=t.INK, relief="flat",
                           borderwidth=0, padx=16, pady=8, font=("monospace", 12))
            pane.insert("1.0", text)
            pane.configure(state="disabled")
            pane.pack(fill="both", expand=True)
        else:
            raise ValueError("This item has no built-in preview.")
    except (OSError, ValueError, RuntimeError, NotImplementedError, struct.error, tk.TclError, zipfile.BadZipFile) as error:
        tk.Label(window, text=str(error), bg=t.BG, fg=t.MUTED, wraplength=520).pack(pady=24)

    def close(_):
        window.destroy()
        return "break"

    window.bind("<Escape>", close)
    window.bind("<space>", close)
    window.wait_visibility()
    window.grab_set()
    window.focus_set()


def archive_members(archive):
    tree = {}
    if len(archive.infolist()) > 20_000:
        raise ValueError("This ZIP has more entries than Ace Files can browse.")
    for item in archive.infolist():
        if "\\" in item.filename or item.filename.startswith("/") or "\x00" in item.orig_filename:
            continue
        parts = item.filename.rstrip("/").split("/")
        if len(parts) > 64 or any(part in ("", ".", "..") for part in parts) or ":" in parts[0]:
            continue
        for depth in range(1, len(parts)):
            tree[tuple(parts[:depth])] = None
        if item.is_dir():
            tree[tuple(parts)] = None
        else:
            tree.setdefault(tuple(parts), item)
    return tree


def browse_zip(parent, path):
    with zipfile.ZipFile(path) as archive:
        members = archive_members(archive)
    window = t.app_window(parent)
    window.title(f"Ace Files · {path.name}")
    window.geometry(f"{min(860, parent.winfo_screenwidth()-32)}x{min(540, parent.winfo_screenheight()-80)}")
    header = tk.Frame(window, bg=t.PANEL, padx=14, pady=10)
    header.pack(fill="x")
    location = tk.StringVar()
    tk.Button(header, text="Up", command=lambda: show(current[:-1])).pack(side="left", padx=(0, 10))
    tk.Label(header, textvariable=location, bg=t.PANEL, fg=t.INK,
             font=(t.BODY, 14), anchor="w").pack(side="left", fill="x", expand=True)
    tk.Label(header, text="ZIP · READ ONLY", bg=t.PANEL, fg=t.CYAN).pack(side="right")
    tk.Frame(window, height=1, bg=t.CYAN).pack(fill="x")
    table = ttk.Treeview(window, columns=("kind", "size"), selectmode="browse", style="AceFiles.Treeview")
    for column, title, width in (("#0", "Name", 360), ("kind", "Kind", 120), ("size", "Size", 120)):
        table.heading(column, text=title)
        table.column(column, width=width, stretch=column == "#0")
    scroll = ttk.Scrollbar(window, command=table.yview)
    scroll.pack(side="right", fill="y")
    table.configure(yscrollcommand=scroll.set)
    table.pack(fill="both", expand=True)
    current = ()
    rows = []

    def show(folder):
        nonlocal current, rows
        current = folder
        location.set("/".join((path.name, *folder)))
        rows = sorted((key for key in members if key[:-1] == folder),
                      key=lambda key: (members[key] is not None, key[-1].casefold()))
        table.delete(*table.get_children())
        for index, key in enumerate(rows):
            item = members[key]
            table.insert("", "end", iid=str(index), text=key[-1],
                         values=("Folder", "") if item is None else ("File", f"{item.file_size:,} B"))

    def select(space=False):
        selection = table.selection()
        if selection:
            key = rows[int(selection[0])]
            item = members[key]
            if item is None:
                if not space:
                    show(key)
                return "break"

            def read(limit):
                with zipfile.ZipFile(path) as archive, archive.open(item) as stream:
                    return stream.read(limit)

            mode = item.external_attr >> 16
            preview(window, key[-1], item.file_size, None if stat.S_ISLNK(mode) else read,
                    kind="Link" if stat.S_ISLNK(mode) else "ZIP member")
        return "break"

    table.bind("<Return>", lambda _: select())
    table.bind("<Double-Button-1>", lambda event: select() if table.identify_row(event.y) else None)
    table.bind("<space>", lambda _: select(space=True))
    window.bind("<Alt-Up>", lambda _: show(current[:-1]))
    window.bind("<Escape>", lambda _: window.destroy())
    show(())
    table.focus_set()
