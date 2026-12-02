"""Read-only previews and archive browsing for Ace Files."""
from base64 import b64encode
import os
from pathlib import Path, PurePosixPath
import queue
import shutil
import stat
import struct
import subprocess
import tarfile
import threading
import tkinter as tk
from tkinter import filedialog, ttk
import zipfile

from . import dialog, theme as t

TEXT_LIMIT = 64 * 1024
IMAGE_LIMIT = 8 * 1024 * 1024
IMAGE_SUFFIXES = {".png", ".gif"}
RENDER_LIMIT = 32 * 1024 * 1024
MEDIA_SUFFIXES = {
    ".jpg": "mjpeg", ".jpeg": "mjpeg", ".webp": "webp_pipe",
    ".mp4": "mov", ".m4v": "mov", ".mov": "mov", ".webm": "matroska", ".mkv": "matroska",
    ".mp3": "mp3", ".wav": "wav", ".ogg": "ogg", ".flac": "flac",
}
AUDIO_SUFFIXES = {".mp3", ".wav", ".ogg", ".flac"}


def image_dimensions(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n") and data[12:16] == b"IHDR":
        return struct.unpack(">II", data[16:24])
    if data.startswith((b"GIF87a", b"GIF89a")):
        return struct.unpack("<HH", data[6:10])
    raise ValueError("Unsupported image format.")



def pdf_page_count(data):
    details = subprocess.run(["pdfinfo", "-"], input=data, capture_output=True,
                             timeout=15, check=True, env={**os.environ, "LC_ALL": "C"}).stdout
    for line in details.splitlines():
        if line.startswith(b"Pages:"):
            count = int(line.partition(b":")[2])
            if count > 0:
                return count
    raise ValueError("Could not read the PDF page count.")


def render_pdf(data, page=1):
    number = str(page)
    return subprocess.run(["pdftoppm", "-f", number, "-l", number, "-scale-to", "640",
                           "-singlefile", "-png", "-"], input=data, capture_output=True,
                          timeout=15, check=True).stdout


def render_media(data, suffix):
    # Limit decoding to the chosen demuxer and the bounded input stream. The
    # cache protocol gives FFmpeg seek support for MP4s with an index at the end.
    args = ["ffmpeg", "-nostdin", "-v", "error", "-threads", "1", "-filter_threads", "1",
            "-filter_complex_threads", "1", "-protocol_whitelist", "cache,pipe",
            "-read_ahead_limit", "-1", "-f", MEDIA_SUFFIXES[suffix]]
    if suffix in AUDIO_SUFFIXES:
        args += ["-t", "10", "-i", "cache:pipe:0", "-filter_complex",
                 "[0:a:0]showwavespic=s=640x180:colors=0x3fd0e8[preview]", "-map", "[preview]"]
    else:
        args += ["-i", "cache:pipe:0", "-map", "0:v:0",
                 "-vf", "scale=640:360:force_original_aspect_ratio=decrease"]
    args += ["-frames:v", "1", "-c:v", "png", "-threads", "1", "-f", "image2pipe", "pipe:1"]
    return subprocess.run(args, input=data, capture_output=True, timeout=15, check=True).stdout


def rendered_preview(window, read, render_image, heading, package, paginated=False):
    result = queue.SimpleQueue()
    data = None
    count = None
    number = 1
    poll = None
    if paginated:
        controls = tk.Frame(window, bg=t.PANEL)
        controls.pack(fill="x")
        previous = t.secondary_button(controls, text="Previous", command=lambda: start(number - 1))
        previous.pack(side="left")
        following = t.secondary_button(controls, text="Next", command=lambda: start(number + 1))
        following.pack(side="right")
        page_info = tk.Label(controls, bg=t.PANEL, fg=t.INK)
        page_info.pack()
    label = tk.Label(window, text=heading, bg=t.BG, fg=t.INK)
    label.pack(fill="x")
    canvas = tk.Canvas(window, bg=t.BG, highlightthickness=0)
    scrollbar = ttk.Scrollbar(window, command=canvas.yview)
    scrollbar.pack(side="right", fill="y")
    canvas.pack(fill="both", expand=True)
    canvas.configure(yscrollcommand=scrollbar.set)
    page_item = canvas.create_image(0, 0, anchor="n")
    canvas.bind("<Configure>", lambda event: canvas.coords(page_item, event.width // 2, 0))
    canvas.bind("<Button-4>", lambda _: canvas.yview_scroll(-3, "units"))
    canvas.bind("<Button-5>", lambda _: canvas.yview_scroll(3, "units"))

    def render(target):
        nonlocal data, count
        try:
            if data is None:
                document = read(RENDER_LIMIT + 1)
                if len(document) > RENDER_LIMIT:
                    raise ValueError("This preview is limited to 32 MiB.")
                data = document
            if paginated:
                if count is None:
                    count = pdf_page_count(data)
                result.put(render_image(data, target))
            else:
                result.put(render_image(data))
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, zipfile.BadZipFile, tarfile.TarError) as error:
            result.put(error)

    def show(target):
        nonlocal poll, number
        poll = None
        if result.empty():
            poll = window.after(80, show, target)
            return
        picture = result.get()
        if isinstance(picture, Exception):
            message = str(picture) if isinstance(picture, ValueError) else "Could not render this preview."
            if isinstance(picture, FileNotFoundError):
                message = f"Install {package} to render this preview."
            label.configure(text=message)
        else:
            try:
                window.picture = tk.PhotoImage(master=window, data=b64encode(picture))
                canvas.itemconfigure(page_item, image=window.picture)
                canvas.configure(scrollregion=(0, 0, window.picture.width(), window.picture.height()))
                canvas.yview_moveto(0)
                label.configure(text="")
                number = target
            except tk.TclError:
                label.configure(text="Could not render this preview.")
        if paginated and count is not None:
            page_info.configure(text=f"Page {number} of {count}")
            previous.configure(state="normal" if number > 1 else "disabled")
            following.configure(state="normal" if number < count else "disabled")

    def start(target):
        nonlocal poll
        if poll is not None or target < 1 or (count is not None and target > count):
            return
        if paginated:
            previous.configure(state="disabled")
            following.configure(state="disabled")
            label.configure(text=f"Rendering PDF page {target}…")
        threading.Thread(target=render, args=(target,), daemon=True).start()
        poll = window.after(80, show, target)

    def stop_polling(event):
        if event.widget is window and poll is not None:
            window.after_cancel(poll)

    window.bind("<Destroy>", stop_polling, add="+")
    start(1)


def preview(parent, name, size, read=None, kind="File"):
    window = t.app_window(parent)
    window.title(f"Preview · {name}")
    window.transient(parent)
    window.geometry(f"{min(720, parent.winfo_screenwidth()-32)}x{min(480, parent.winfo_screenheight()-80)}")
    header = tk.Frame(window, bg=t.PANEL, padx=16, pady=12)
    header.pack(fill="x")
    tk.Label(header, text=name, bg=t.PANEL, fg=t.INK, font=(t.BODY, 18),
             wraplength=480, justify="left").pack(side="left")
    t.secondary_button(header, text="Close", command=window.destroy).pack(side="right")
    tk.Frame(window, height=1, bg=t.CYAN).pack(fill="x")
    tk.Label(window, text=f"{kind}  ·  {size:,} bytes", bg=t.BG, fg=t.CYAN,
             padx=16, pady=8).pack(fill="x", anchor="w")
    suffix = PurePosixPath(name).suffix.casefold()
    try:
        if read is not None and suffix == ".pdf":
            rendered_preview(window, read, render_pdf, "Rendering PDF page 1…", "poppler-utils", paginated=True)
        elif read is not None and suffix in MEDIA_SUFFIXES:
            heading = "Rendering waveform from the first 10 seconds…" if suffix in AUDIO_SUFFIXES else "Rendering first frame…"
            rendered_preview(window, read, lambda data: render_media(data, suffix), heading, "ffmpeg")
        elif read is not None and suffix in IMAGE_SUFFIXES and size <= IMAGE_LIMIT:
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
    except (OSError, ValueError, RuntimeError, NotImplementedError, struct.error, tk.TclError, zipfile.BadZipFile, tarfile.TarError) as error:
        tk.Label(window, text=str(error), bg=t.BG, fg=t.MUTED, wraplength=520).pack(pady=24)

    def close(_):
        window.destroy()
        return "break"

    window.bind("<Escape>", close)
    window.bind("<space>", close)
    window.wait_visibility()
    window.grab_set()
    window.focus_set()


ARCHIVE_SUFFIXES = (".zip", ".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz", ".tbz2", ".tar.xz", ".txz")
ARCHIVE_ERRORS = (OSError, ValueError, RuntimeError, NotImplementedError, tarfile.TarError, zipfile.BadZipFile)


def archive_suffix(path):
    return next((suffix for suffix in ARCHIVE_SUFFIXES if path.name.casefold().endswith(suffix)), "")


def open_archive(path):
    if archive_suffix(path) == ".zip":
        return zipfile.ZipFile(path)
    return tarfile.open(path, "r:*")


def member_size(item):
    return item.file_size if isinstance(item, zipfile.ZipInfo) else item.size


def regular_member(item):
    if isinstance(item, zipfile.ZipInfo):
        return stat.S_IFMT(item.external_attr >> 16) in (0, stat.S_IFREG)
    return item.isfile()


def read_member(archive, item):
    return archive.open(item) if isinstance(item, zipfile.ZipInfo) else archive.extractfile(item)


def archive_members(archive):
    tree = {}
    items = archive.infolist() if isinstance(archive, zipfile.ZipFile) else archive
    for count, item in enumerate(items, 1):
        if count > 20_000:
            raise ValueError("This archive has more entries than Ace Files can browse.")
        name = item.orig_filename if isinstance(item, zipfile.ZipInfo) else item.name
        if "\\" in name or name.startswith("/") or "\x00" in name:
            continue
        # Tar archives made with `tar -cf archive.tar .` use a relative ./ prefix.
        if isinstance(item, tarfile.TarInfo):
            while name.startswith("./"):
                name = name[2:]
        parts = name.rstrip("/").split("/")
        if len(parts) > 64 or any(part in ("", ".", "..") for part in parts) or ":" in parts[0]:
            continue
        for depth in range(1, len(parts)):
            tree[tuple(parts[:depth])] = None
        directory = item.is_dir() if isinstance(item, zipfile.ZipInfo) else item.isdir()
        if directory:
            tree[tuple(parts)] = None
        else:
            tree.setdefault(tuple(parts), item)
    return tree


def extract_archive(path, destination, selection, cancel, report):
    with open_archive(path) as archive:
        members = archive_members(archive)
        if selection and selection not in members:
            raise ValueError("This archive has changed. Open it again to extract the selected item.")
        selected = {key: item for key, item in members.items() if key[:len(selection)] == selection}
        for item in selected.values():
            if item is not None and not regular_member(item):
                raise ValueError("The selection contains a link or special file. Select regular files to extract.")
        total = sum(member_size(item) for item in selected.values() if item is not None)
        if total > shutil.disk_usage(destination.parent).free:
            raise ValueError("The destination does not have enough free space.")
        destination.mkdir(mode=0o700)
        copied = 0
        try:
            for key, item in selected.items():
                if cancel.is_set():
                    raise InterruptedError("Extraction cancelled.")
                target = destination.joinpath(*key)
                if item is None:
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with read_member(archive, item) as source, target.open("xb") as output:
                    while chunk := source.read(256 * 1024):
                        if cancel.is_set():
                            raise InterruptedError("Extraction cancelled.")
                        output.write(chunk)
                        copied += len(chunk)
                        report(copied, total)
        except BaseException:
            shutil.rmtree(destination)
            raise


def browse_archive(parent, path):
    with open_archive(path) as archive:
        members = archive_members(archive)
    window = t.app_window(parent)
    window.title(f"Ace Files · {path.name}")
    window.geometry(f"{min(860, parent.winfo_screenwidth()-32)}x{min(540, parent.winfo_screenheight()-80)}")
    header = tk.Frame(window, bg=t.PANEL, padx=14, pady=10)
    header.pack(fill="x")
    location = tk.StringVar()
    status = tk.StringVar()
    cancel = threading.Event()
    running = False
    mailbox = queue.SimpleQueue()
    last_progress = (0, 0)

    t.secondary_button(header, text="Up", command=lambda: show(current[:-1])).pack(side="left", padx=(0, 10))
    tk.Label(header, textvariable=location, bg=t.PANEL, fg=t.INK,
             font=(t.BODY, 14), anchor="w").pack(side="left", fill="x", expand=True)
    format_name = "ZIP" if archive_suffix(path) == ".zip" else "TAR"
    tk.Label(header, text=f"{format_name} · READ ONLY", bg=t.PANEL, fg=t.CYAN).pack(side="right")
    tk.Frame(window, height=1, bg=t.CYAN).pack(fill="x")
    actions = tk.Frame(window, bg=t.PANEL, padx=12, pady=6)
    actions.pack(fill="x")
    extract = t.primary_button(actions, text="Extract all…", command=lambda: start_extract(()))
    extract.pack(side="left")
    selected_button = t.secondary_button(actions, text="Extract selected…", command=lambda: start_extract(selected_key()))
    selected_button.pack(side="left", padx=6)
    stop = t.secondary_button(actions, text="Cancel extraction", command=cancel.set, state="disabled")
    stop.pack(side="left")
    tk.Label(window, textvariable=status, bg=t.BG, fg=t.CYAN, padx=12, pady=5,
             wraplength=680).pack(side="bottom", fill="x")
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
                         values=("Folder", "") if item is None else ("File", f"{member_size(item):,} B"))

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
                with open_archive(path) as archive:
                    current_item = archive_members(archive).get(key)
                    if current_item is None or not regular_member(current_item):
                        raise ValueError("This archive has changed. Open it again to preview the selected item.")
                    with read_member(archive, current_item) as stream:
                        return stream.read(limit)

            regular = regular_member(item)
            preview(window, key[-1], member_size(item), read if regular else None,
                    kind="Archive member" if regular else "Link or special file")
        return "break"

    def selected_key():
        selection = table.selection()
        return rows[int(selection[0])] if selection else None

    def start_extract(key):
        nonlocal running, last_progress
        if running or key is None:
            return
        folder = filedialog.askdirectory(parent=window, title="Choose where to extract the archive", mustexist=True)
        if not folder:
            return
        destination = Path(folder) / (path.name[:-len(archive_suffix(path))] + " extracted")
        if not dialog.confirm(window, "Extract archive", f"Create a new folder at {destination}?", "Extract"):
            return
        cancel.clear()
        running = True
        last_progress = (0, 0)
        extract.configure(state="disabled")
        selected_button.configure(state="disabled")
        stop.configure(state="normal")
        status.set("Extracting…")

        def progress(done, total):
            nonlocal last_progress
            last_progress = (done, total)

        def worker():
            try:
                extract_archive(path, destination, key, cancel, progress)
            except ARCHIVE_ERRORS as error:
                mailbox.put(str(error))
            else:
                mailbox.put(f"Extracted to {destination}")

        threading.Thread(target=worker, daemon=True).start()
        window.after(100, check)

    def check():
        nonlocal running
        if mailbox.empty():
            done, total = last_progress
            if total:
                status.set(f"Extracting… {done * 100 // total}%")
            window.after(100, check)
            return
        running = False
        status.set(mailbox.get())
        extract.configure(state="normal")
        selected_button.configure(state="normal")
        stop.configure(state="disabled")

    def close():
        if running:
            cancel.set()
            return
        window.destroy()

    table.bind("<Return>", lambda _: select())
    table.bind("<Double-Button-1>", lambda event: select() if table.identify_row(event.y) else None)
    table.bind("<space>", lambda _: select(space=True))
    window.bind("<Alt-Up>", lambda _: show(current[:-1]))
    window.bind("<Escape>", lambda _: close())
    window.protocol("WM_DELETE_WINDOW", close)
    show(())
    table.focus_set()
