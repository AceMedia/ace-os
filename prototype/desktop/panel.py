from datetime import datetime
import re
from collections import deque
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
    tk.Button(panel, image=logo, command=toggle, bg=t.BG, activebackground=t.PANEL,
              highlightthickness=1, padx=9, pady=2).pack(side="left")
    if show_desktop is not None:
        tk.Button(panel, text="Desktop", command=show_desktop, bg=t.BG, fg=t.INK,
                  font=(t.BODY, 13), padx=12, pady=4).pack(side="left", padx=(8, 0))
        windows = tk.Button(panel, text="Windows", bg=t.BG, fg=t.INK,
                            font=(t.BODY, 13), padx=12, pady=4)
        windows.pack(side="left", padx=(8, 0))
        switcher(root, windows, workspace)
    clock = tk.Label(panel, font=(t.PIXEL, 9), bg=t.PANEL, fg=t.INK, justify="right")
    clock.pack(side="right")
    notes = deque(maxlen=30)
    preferences = getattr(workspace, "ace_appearance", None)
    notification_button = None
    if preferences is not None:
        def open_notifications():
            sidebar = getattr(root, "ace_notifications", None)
            if sidebar is not None and sidebar.winfo_exists():
                sidebar.destroy()
                return
            sidebar = tk.Toplevel(workspace, bg=t.BG)
            root.ace_notifications = sidebar
            sidebar.title("Notifications")
            sidebar.geometry(f"320x380+{max(0, root.winfo_width() - 328)}+32")
            tk.Label(sidebar, text="NOTIFICATIONS", font=(t.PIXEL, 10), fg=t.ORANGE).pack(anchor="w", padx=14, pady=14)
            contents = tk.Listbox(sidebar)
            contents.pack(fill="both", expand=True, padx=14, pady=(0, 14))
            for item in notes or ("No desktop notifications yet.",):
                contents.insert("end", item)

        notification_button = tk.Button(panel, text="Notices", command=open_notifications,
                                        font=(t.PIXEL, 8), padx=6)
        status = getattr(workspace, "ace_status", None)
        if status is not None:
            def record(*_):
                notes.appendleft(status.get())
            status.trace_add("write", record)

    if show_desktop is not None:
        tasks = tk.Frame(panel, bg=t.PANEL)
        tasks.pack(side="left", fill="x", expand=True, padx=(12, 4))
        taskbar(tasks)

    def tick():
        now = datetime.now()
        if notification_button is not None:
            if preferences.values["notifications"]:
                notification_button.pack(side="right", padx=8)
            else:
                notification_button.pack_forget()
        pattern = "%H:%M\n%d %b" if preferences is not None and preferences.values["show_date"] else "%H:%M"
        clock.configure(text=now.strftime(pattern))
        clock.after(1000, tick)

    tick()
    return panel

def reserve(window, panel, appearance):
    """Keep the bottom panel outside the area used by maximized windows."""
    previous = None
    edge = 3
    tick = 0
    screen = None

    def position():
        nonlocal previous, tick, screen
        try:
            if window.winfo_ismapped():
                if tick % 10 == 0:
                    display = subprocess.check_output(["xrandr", "--current"], text=True, timeout=2)
                    size = re.search(r"current (\d+) x (\d+)", display)
                    if size is not None:
                        screen = tuple(map(int, size.groups()))
                tick += 1
                if screen is not None:
                    width, screen_height = screen
                    full_height = 2 + panel.winfo_reqheight()
                    auto = appearance.values["autohide"]
                    was_open = previous is not None and previous[2] > edge
                    threshold = full_height if was_open else edge
                    menu = getattr(window, "ace_window_menu", None)
                    menu_open = appearance.keep_taskbar_open() or (menu is not None and menu.winfo_ismapped())
                    visible = not auto or menu_open or window.winfo_pointery() >= screen_height - threshold
                    height = full_height if visible else edge
                    reserved = 0 if auto else full_height
                    state = (width, screen_height, height, reserved)
                    if previous != state:
                        info = subprocess.check_output(
                            ["xwininfo", "-name", window.title()], text=True, timeout=2)
                        window_id = re.search(r"Window id: (0x[0-9a-f]+)", info)
                        if window_id is not None:
                            if visible:
                                panel.pack(fill="x")
                                window.lift()
                            else:
                                panel.pack_forget()
                            window.geometry(f"{width}x{height}+0+{max(0, screen_height - height)}")
                            subprocess.run(
                                ["xprop", "-id", window_id[1], "-f", "_NET_WM_STRUT_PARTIAL", "32c",
                                 "-set", "_NET_WM_STRUT_PARTIAL",
                                 f"0, 0, 0, {reserved}, 0, 0, 0, 0, 0, 0, 0, {width - 1}"],
                                check=True, timeout=2)
                            previous = state
        except (OSError, subprocess.SubprocessError):
            pass
        window.after(125, position)

    position()
