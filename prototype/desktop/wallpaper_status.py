"""Continuous desktop projection of the terminal Ace logo."""
from functools import lru_cache
import math
import os
from pathlib import Path
import subprocess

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


def system_text():
    uptime = int(float(Path("/proc/uptime").read_text().split()[0]))
    hours, minutes = divmod(uptime // 60, 60)
    memory, _ = widgets.system()
    storage, _ = widgets.storage()
    return f"Uptime  {hours}h {minutes:02}m\nLoad    {os.getloadavg()[0]:.2f} · {os.cpu_count()} CPUs\nMemory  {memory}\nStorage {storage}"


def attach(canvas, appearance):
    phase = 0
    info = ""
    font = "monospace"
    items = []

    def animate():
        nonlocal phase, info
        visible = appearance.values["wallpaper_status"] and canvas.winfo_viewable()
        if not visible:
            if items:
                canvas.delete("wallpaper-status")
                items.clear()
            canvas.after(500, animate)
            return
        width, height = canvas.winfo_width(), canvas.winfo_height()
        compact = width < 630
        size = max(6, min(15, width // (34 if compact else 61), height // (35 if compact else 24)))
        left = width // 2 if compact else width // 2 - size * 6
        top = height // 2 - size * (5 if compact else 0)
        info_x = width // 2 if compact else left + size * 16
        info_y = top + size * 12 if compact else top
        try:
            layers = frame(phase % 48)
            if phase % 20 == 0 or not info:
                info = system_text()
        except (OSError, ValueError, KeyError, subprocess.SubprocessError):
            canvas.after(1000, animate)
            return
        if not items:
            items.extend(canvas.create_text(0, 0, tags="wallpaper-status") for _ in range(5))
        depths = (t.CYAN, t.VIOLET, t.ORANGE if t.mode == "dark" else "#904a00")
        for item, text, colour in zip(items[:3], layers, depths):
            canvas.coords(item, left, top)
            canvas.itemconfigure(item, text=text, fill=colour, font=(font, -size, "bold"))
        for item, offset, colour in ((items[3], 1, t.BG), (items[4], 0, t.INK)):
            canvas.coords(item, info_x + offset, info_y + offset)
            canvas.itemconfigure(item, text=info, fill=colour, font=(font, -size),
                                 anchor="center" if compact else "w", justify="left")
        canvas.tag_raise("wallpaper-status")
        phase += 1
        canvas.after(95, animate)

    canvas.after(120, animate)
