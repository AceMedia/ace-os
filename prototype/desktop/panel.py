from datetime import datetime
import re
import shutil
import subprocess
import tkinter as tk
from . import theme as t
from .windows import switcher, taskbar


def dock(root):
    if not all(shutil.which(tool) for tool in ("xprop", "xrandr", "xwininfo")):
        return root
    window = tk.Toplevel(root)
    window.title("Ace Panel")
    window.attributes("-type", "dock")
    window.resizable(False, False)
    window.geometry(f"{root.winfo_screenwidth()}x56+0-0")
    return window


def build(root, logo, toggle, show_desktop, workspace):
    if show_desktop is not None:
        tk.Frame(root, height=2, bg=t.ORANGE).pack(fill="x")
    panel = tk.Frame(root, bg=t.PANEL, padx=22, pady=9)
    panel.pack(fill="x")
    tk.Label(panel, image=logo, bg=t.PANEL).pack(side="left", padx=(0, 12))
    tk.Label(panel, text="ACE AIO OS", font=(t.PIXEL, 10), bg=t.PANEL,
             fg=t.ORANGE).pack(side="left", padx=(0, 26))
    tk.Button(panel, text="Apps", command=toggle, bg=t.BG, fg=t.INK,
              font=(t.BODY, 13), padx=12, pady=4).pack(side="left")
    if show_desktop is not None:
        tk.Button(panel, text="Desktop", command=show_desktop, bg=t.BG, fg=t.INK,
                  font=(t.BODY, 13), padx=12, pady=4).pack(side="left", padx=(8, 0))
        windows = tk.Button(panel, text="Windows", bg=t.BG, fg=t.INK,
                            font=(t.BODY, 13), padx=12, pady=4)
        windows.pack(side="left", padx=(8, 0))
        switcher(root, windows, workspace)
    clock = tk.Label(panel, font=(t.PIXEL, 9), bg=t.PANEL, fg=t.INK, justify="right")
    clock.pack(side="right")

    if show_desktop is not None:
        tasks = tk.Frame(panel, bg=t.PANEL)
        tasks.pack(side="left", fill="x", expand=True, padx=(12, 4))
        taskbar(tasks)

    def tick():
        now = datetime.now()
        pattern = "%H:%M\n%d %b" if show_desktop is not None else "%H:%M"
        clock.configure(text=now.strftime(pattern))
        clock.after(1000, tick)

    tick()
    return panel

def reserve(window, panel):
    """Keep the bottom panel outside the area used by maximized windows."""
    previous = None

    def position():
        nonlocal previous
        try:
            if window.winfo_ismapped():
                display = subprocess.check_output(["xrandr", "--current"], text=True, timeout=2)
                size = re.search(r"current (\d+) x (\d+)", display)
                if size is not None:
                    width, screen_height = map(int, size.groups())
                    height = panel.winfo_rooty() - window.winfo_rooty() + panel.winfo_reqheight()
                    if previous != (width, screen_height, height):
                        info = subprocess.check_output(
                            ["xwininfo", "-name", window.title()], text=True, timeout=2)
                        window_id = re.search(r"Window id: (0x[0-9a-f]+)", info)
                        if window_id is not None:
                            window.geometry(f"{width}x{height}+0+{max(0, screen_height - height)}")
                            subprocess.run(
                                ["xprop", "-id", window_id[1], "-f", "_NET_WM_STRUT_PARTIAL", "32c",
                                 "-set", "_NET_WM_STRUT_PARTIAL",
                                 f"0, 0, 0, {height}, 0, 0, 0, 0, 0, 0, 0, {width - 1}"],
                                check=True, timeout=2)
                            previous = (width, screen_height, height)
        except (OSError, subprocess.SubprocessError):
            pass
        window.after(1200, position)

    position()
