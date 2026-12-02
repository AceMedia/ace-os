"""Continuous desktop projection of the terminal Ace logo."""
from functools import lru_cache
import math
import os
import platform
import shutil
from pathlib import Path
import subprocess
from time import monotonic

from . import theme as t, widgets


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


def system_text(columns=40):
    uptime = int(float(Path("/proc/uptime").read_text().split()[0]))
    hours, minutes = divmod(uptime // 60, 60)
    memory, _ = widgets.system()
    disk = shutil.disk_usage(Path.home())
    load = " / ".join(f"{value:.2f}" for value in os.getloadavg())
    routes = Path("/proc/net/route").read_text().splitlines()[1:]
    network = "Default route ready" if any(row.split()[1:2] == ["00000000"] for row in routes) else "No IPv4 default route"
    fields = (*system_identity(), ("Cores", f"{os.cpu_count()} logical"),
              ("Uptime", f"{hours}h {minutes:02}m"), ("Load", load), ("Memory", memory),
              ("Storage", f"{disk.free / 1024**3:.1f} / {disk.total / 1024**3:.1f} GiB free"), ("Network", network))
    return "\n".join(f"{label:<8}  {value if len(value) <= columns else value[:columns-1] + '…'}"
                     for label, value in fields)


def attach(canvas, appearance):
    phase = 0
    info = ""
    previous_columns = None
    next_refresh = 0
    backdrop = None
    font = "monospace"
    items = []
    rendered = None

    def animate():
        nonlocal phase, info, previous_columns, next_refresh, backdrop, rendered
        visible = appearance.values["wallpaper_status"] and canvas.winfo_viewable()
        if not visible:
            if items:
                canvas.delete("wallpaper-status")
                items.clear()
                backdrop = None
                rendered = None
            canvas.after(500, animate)
            return
        width, height = canvas.winfo_width(), canvas.winfo_height()
        compact = width < 760
        size = max(8, min(23, width // (32 if compact else 67), height // (39 if compact else 24)))
        left = width // 2 if compact else width // 2 - size * 14
        top = height // 2 - size * (8 if compact else 0)
        info_x = width // 2 if compact else left + size * 16
        info_y = top + size * 15 if compact else top
        motion = appearance.values["wallpaper_status_motion"]
        try:
            layers = frame(phase % 48 if motion else 0)
            columns = max(13, min(46, int((width - info_x - 14) / (size * 0.6)) - 8)) if not compact else 38
            now = monotonic()
            if now >= next_refresh or columns != previous_columns:
                info = system_text(columns)
                previous_columns = columns
                next_refresh = now + 2
        except (OSError, ValueError, KeyError, subprocess.SubprocessError):
            canvas.after(1000, animate)
            return
        key = (width, height, motion, info, t.mode, appearance.values["wallpaper_status_contrast"],
               appearance.values["wallpaper_status_position"])
        if not motion and key == rendered:
            canvas.after(300, animate)
            return
        rendered = key
        if not items:
            backdrop = canvas.create_rectangle(0, 0, 0, 0, tags="wallpaper-status", width=0)
            items.extend(canvas.create_text(0, 0, tags="wallpaper-status") for _ in range(5))
        depths = (t.CYAN, t.VIOLET, t.ORANGE if t.mode == "dark" else "#904a00")
        for item, text, colour in zip(items[:3], layers, depths):
            canvas.coords(item, left, top)
            canvas.itemconfigure(item, text=text, fill=colour, font=(font, -size, "bold"))
        for item, offset, colour in ((items[3], 1, t.BG), (items[4], 0, t.INK)):
            canvas.coords(item, info_x + offset, info_y + offset)
            canvas.itemconfigure(item, text=info, fill=colour, font=(font, -size),
                                 anchor="center" if compact else "w", justify="left")
        contrast = appearance.values["wallpaper_status_contrast"]
        canvas.itemconfigure(backdrop, state="hidden")
        bounds = canvas.bbox("wallpaper-status")
        position = appearance.values["wallpaper_status_position"]
        if bounds:
            x1, y1, x2, y2 = bounds
            margin = 40
            available = height - 2 * margin
            offset = 0
            if y2 - y1 <= available:
                offset = {"Top": margin - y1, "Bottom": height - margin - y2}.get(position, 0)
            if offset:
                for item in items:
                    canvas.move(item, 0, offset)
            if contrast:
                canvas.coords(backdrop, x1 - 8, y1 + offset - 8, x2 + 8, y2 + offset + 8)
                canvas.itemconfigure(backdrop, state="normal", fill=t.BG)
        canvas.tag_raise("wallpaper-status")
        if motion:
            phase += 1
        canvas.after(95 if motion else 300, animate)

    canvas.after(120, animate)
