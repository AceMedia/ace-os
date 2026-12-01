import shutil
import tkinter as tk
from pathlib import Path
from . import theme as t


def system():
    memory = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        name, _, value = line.partition(":")
        if name in ("MemTotal", "MemAvailable"):
            memory[name] = int(value.split()[0])
    used = memory["MemTotal"] - memory["MemAvailable"]
    return f"{used / 1048576:.1f} / {memory['MemTotal'] / 1048576:.1f} GiB RAM", "Memory in use"


def storage():
    usage = shutil.disk_usage(Path.home())
    return f"{usage.free / 1048576:,.0f} MiB free", "Home filesystem"


def card(parent, title, accent, read):
    tile = tk.Frame(parent, bg=t.PANEL, padx=20, pady=18)
    tk.Frame(tile, bg=accent, width=32, height=4).pack(anchor="w", pady=(0, 15))
    tk.Label(tile, text=title, bg=t.PANEL, fg=accent, font=(t.PIXEL, 9)).pack(anchor="w")
    value = tk.Label(tile, bg=t.PANEL, fg=t.INK, font=(t.BODY, 23))
    value.pack(anchor="w", pady=(8, 2))
    detail = tk.Label(tile, bg=t.PANEL, fg=t.MUTED, font=(t.BODY, 12))
    detail.pack(anchor="w")

    def refresh():
        try:
            main, sub = read()
        except (OSError, ValueError, KeyError):
            main, sub = "Unavailable", "Waiting for system data"
        value.config(text=main)
        detail.config(text=sub)
        tile.after(2000, refresh)

    refresh()
    return tile
