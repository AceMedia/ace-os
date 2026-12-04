"""Continuous desktop projection of the terminal Ace logo."""
from functools import lru_cache
import math
import os
import platform
import shutil
from pathlib import Path
import subprocess
from time import monotonic
from tkinter import font as tkfont

from . import panel_colours, theme as t, widgets


@lru_cache(maxsize=1)
def logo():
    path = Path(__file__).resolve().parents[1] / "ace-info"
    result = subprocess.check_output(["sh", str(path) if path.is_file() else "/usr/bin/ace-info",
                                      "--ascii-logo"], text=True, timeout=3)
    return tuple(result.splitlines())


@lru_cache(maxsize=48)
def frame(index):
    lines = logo()
    angle = math.tau * index / 48
    pitch = 0.24 * math.sin(angle)
    yaw_cos, yaw_sin = math.cos(angle), math.sin(angle)
    pitch_cos, pitch_sin = math.cos(pitch), math.sin(pitch)
    front = {}
    for row, line in enumerate(lines):
        for column, glyph in enumerate(line):
            if glyph == " ":
                continue
            x, y = column - 23, 2 * (row - 7)
            for layer, z in enumerate((-3, 0, 3)):
                tx = x * yaw_cos + z * yaw_sin
                depth = -x * yaw_sin + z * yaw_cos
                ty = y * pitch_cos - depth * pitch_sin
                depth = y * pitch_sin + depth * pitch_cos
                scale = 85 / (85 - depth)
                cell = round(23 + tx * scale), round(7 + ty * scale / 2)
                if 0 <= cell[0] < 47 and 0 <= cell[1] < len(lines):
                    if cell not in front or front[cell][0] < depth:
                        front[cell] = depth, layer, ":" if layer == 1 else glyph
    layers = [[[" "] * 47 for _ in lines] for _ in range(3)]
    for (x, y), (_, tint, glyph) in front.items():
        layers[tint][y][x] = glyph
    return tuple("\n".join("".join(row) for row in layer) for layer in layers)


@lru_cache(maxsize=1)
def system_identity():
    profile = Path("/etc/ace-os/install-profile")
    cpu = next((line.partition(":")[2].strip()
                for line in Path("/proc/cpuinfo").read_text().splitlines()
                if line.startswith(("model name", "Hardware"))), platform.machine())
    packages = Path("/var/lib/dpkg/status")
    installed = packages.read_text(errors="replace").count("\nStatus: install ok installed\n") if packages.is_file() else None
    return (
        ("Host", platform.node()), ("Profile", profile.read_text().strip() if profile.is_file() else "Live"),
        ("Arch", platform.machine()), ("Kernel", platform.release()), ("CPU", cpu),
        ("Shell", Path(os.environ.get("SHELL", "/bin/sh")).name),
        ("Packages", f"{installed:,} installed" if installed is not None else "Unavailable"),
    )


def system_fields():
    uptime = int(float(Path("/proc/uptime").read_text().split()[0]))
    hours, minutes = divmod(uptime // 60, 60)
    memory, _ = widgets.system()
    disk = shutil.disk_usage(Path.home())
    load = " / ".join(f"{value:.2f}" for value in os.getloadavg())
    routes = Path("/proc/net/route").read_text().splitlines()[1:]
    network = "Default route ready" if any(row.split()[1:2] == ["00000000"] for row in routes) else "No IPv4 default route"
    return (*system_identity(), ("Cores", f"{os.cpu_count()} logical"),
            ("Uptime", f"{hours}h {minutes:02}m"), ("Load", load), ("Memory", memory),
            ("Storage", f"{disk.free / 1024**3:.1f} / {disk.total / 1024**3:.1f} GiB free"), ("Network", network))


FIELD_COLOURS = {
    "Host": 0, "Profile": 0, "Arch": 1, "Kernel": 1, "CPU": 1,
    "Shell": 2, "Packages": 2, "Cores": 1, "Uptime": 3, "Load": 3,
    "Memory": 3, "Storage": 3, "Network": 2,
}


def fit_text(text, limit, font):
    if font.measure(text) <= limit:
        return text
    # This layer uses a monospace font, so prefix widths are nondecreasing.
    low, high = 0, len(text)
    while low < high:
        middle = (low + high + 1) // 2
        if font.measure(text[:middle] + "…") <= limit:
            low = middle
        else:
            high = middle - 1
    return text[:low] + "…"



def attach(canvas, appearance):
    phase = 0
    fields = ()
    next_refresh = 0
    backdrop = None
    text_font = tkfont.Font(root=canvas, family="monospace", size=-12)
    mark_font = tkfont.Font(root=canvas, family="monospace", size=-12, weight="bold")
    items = []
    rendered = None
    drawn_frame = None
    timer = None

    def visible():
        return appearance.values["wallpaper_status"] and canvas.winfo_viewable()

    def refresh(_event=None):
        nonlocal timer, rendered, drawn_frame
        if visible():
            if timer is None:
                timer = canvas.after_idle(animate)
        else:
            if timer is not None:
                canvas.after_cancel(timer)
                timer = None
            if items:
                canvas.delete("wallpaper-status")
                items.clear()
                rendered = drawn_frame = None

    def animate():
        nonlocal phase, fields, next_refresh, backdrop, rendered, drawn_frame, timer
        timer = None
        if not visible():
            refresh()
            return
        width, height = canvas.winfo_width(), canvas.winfo_height()
        compact = width < 760
        size = max(8, min(23, width // (32 if compact else 67), height // (39 if compact else 24)))
        motion = appearance.values["wallpaper_status_motion"]
        index = phase % 48 if motion else 0
        try:
            layers = frame(index)
            now = monotonic()
            if now >= next_refresh:
                fields = system_fields()
                next_refresh = now + 2
        except (OSError, ValueError, KeyError, subprocess.SubprocessError):
            timer = canvas.after(1000, animate)
            return
        contrast = appearance.values["wallpaper_status_contrast"]
        position = appearance.values["wallpaper_status_position"]
        key = (width, height, fields, t.mode, contrast, position)
        if not items:
            backdrop = canvas.create_rectangle(0, 0, 0, 0, tags="wallpaper-status", width=0)
            items.extend(canvas.create_text(0, 0, tags=("wallpaper-status", "status-mark"), font=mark_font)
                         for _ in range(3))
            for _ in fields:
                items.extend(canvas.create_text(0, 0, tags=("wallpaper-status", tag), anchor="nw", font=text_font)
                             for tag in ("status-label", "status-value"))

        if key != rendered:
            mark_font.configure(size=-size)
            text_font.configure(size=-max(8, size - 1))
            row_height = text_font.metrics("linespace") + 2
            stats_height = row_height * len(fields)
            mark_width = mark_font.measure("M" * 47)
            mark_height = mark_font.metrics("linespace") * len(logo())
            label_width = max(text_font.measure(label) for label, _ in fields) + size
            gap = size * 2
            available = width - 28 if compact else width - mark_width - gap - 32
            value_width = max(text_font.measure("…"), available - label_width)
            fitted = [(label, fit_text(value, value_width, text_font)) for label, value in fields]
            stats_width = label_width + max(text_font.measure(value) for _, value in fitted)
            block_height = mark_height + gap + stats_height if compact else max(mark_height, stats_height)
            block_top = max(6, {"Top": 40, "Bottom": height - 40 - block_height}.get(
                position, (height - block_height) // 2))
            block_width = max(mark_width, stats_width) if compact else mark_width + gap + stats_width
            left = (width - block_width) // 2
            content_x = (width - stats_width) // 2 if compact else left + mark_width + gap
            content_y = block_top + (mark_height + gap if compact else (block_height - stats_height) // 2)
            mark_x = width // 2 if compact else left + mark_width // 2
            mark_y = block_top + (mark_height if compact else block_height) // 2
            colours = ("#ffbb54", "#7ce0e7", "#c7acf9", "#c8e87e") if t.mode == "dark" else (
                "#894500", "#12626b", "#65469f", "#46610c")
            for row, (label, value) in enumerate(fitted):
                label_item, value_item = items[3 + 2 * row:5 + 2 * row]
                y = content_y + row_height * row
                canvas.coords(label_item, content_x, y)
                canvas.coords(value_item, content_x + label_width, y)
                colour = colours[FIELD_COLOURS[label]]
                canvas.itemconfigure(label_item, text=label, fill=colour)
                canvas.itemconfigure(value_item, text=value, fill=panel_colours.mix(t.INK, colour, .38))
            for item, colour in zip(items[:3], (t.CYAN, t.VIOLET, colours[0])):
                canvas.coords(item, mark_x, mark_y)
                canvas.itemconfigure(item, fill=colour)
            canvas.coords(backdrop, left - 8, block_top - 8, left + block_width + 8, block_top + block_height + 8)
            canvas.itemconfigure(backdrop, state="normal" if contrast else "hidden", fill=t.BG)
            canvas.tag_raise("wallpaper-status")
            rendered = key

        if index != drawn_frame:
            for item, text in zip(items[:3], layers):
                canvas.itemconfigure(item, text=text)
            drawn_frame = index
        if motion:
            phase += 1
        timer = canvas.after(95 if motion else 300, animate)

    canvas.bind("<Map>", refresh, add="+")
    canvas.bind("<Unmap>", refresh, add="+")
    refresh()
    return refresh
