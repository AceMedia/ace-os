"""Window listing and activation through the EWMH window manager."""
import re
import shutil
import subprocess
import tkinter as tk
from . import theme as t


def query():
    client_list = subprocess.check_output(
        ["xprop", "-root", "-notype", "_NET_CLIENT_LIST"], text=True, timeout=2)
    items = []
    for window_id in re.findall(r"0x[0-9a-f]+", client_list):
        properties = subprocess.run(
            ["xprop", "-id", window_id, "-notype", "_NET_WM_NAME", "WM_NAME", "_NET_WM_WINDOW_TYPE"],
            capture_output=True, text=True, timeout=2, check=False).stdout
        if "_NET_WM_WINDOW_TYPE_DOCK" in properties:
            continue
        titles = re.findall(r'^(?:_NET_WM_NAME|WM_NAME) = "(.*)"$', properties, re.MULTILINE)
        if titles and titles[0] not in {"Applications", "Ace AIO OS Desktop"}:
            items.append((window_id, titles[0]))
    return items


def activate(window_id):
    subprocess.Popen(["wmctrl", "-ia", window_id],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def taskbar(frame):
    shown = None

    def refresh():
        nonlocal shown
        try:
            items = query()
            active = subprocess.check_output(
                ["xprop", "-root", "-notype", "_NET_ACTIVE_WINDOW"], text=True, timeout=2)
            active_id = re.search(r"0x[0-9a-f]+", active)
        except (OSError, subprocess.SubprocessError):
            frame.after(1500, refresh)
            return

        # Keep room for the system controls. The Windows menu lists overflow.
        visible = items[:min(6, frame.winfo_width() // 132)]
        focused = active_id[0] if active_id else None
        state = (visible, focused)
        if state != shown:
            for button in frame.winfo_children():
                button.destroy()
            for window_id, title in visible:
                label = title if len(title) <= 14 else title[:13] + "…"
                selected = window_id == focused
                tk.Button(frame, text=label, width=12, font=(t.BODY, 12),
                          bg=t.ORANGE if selected else t.BG,
                          fg=t.BG if selected else t.INK,
                          command=lambda key=window_id: activate(key)).pack(side="left", padx=(0, 4))
            shown = state
        frame.after(1500, refresh)

    if shutil.which("wmctrl"):
        frame.after_idle(refresh)


def switcher(parent, button, workspace):
    menu = tk.Menu(parent, tearoff=False, bg=t.PANEL, fg=t.INK,
                   activebackground=t.ORANGE, activeforeground=t.BG, font=(t.BODY, 14))

    parent.ace_window_menu = menu

    def show(event=None):
        menu.delete(0, "end")
        try:
            items = query()
        except (OSError, subprocess.SubprocessError):
            items = []
        for window_id, title in items:
            menu.add_command(label=title[:65], command=lambda key=window_id: activate(key))
        if not items:
            menu.add_command(label="No windows available", state="disabled")
        menu.update_idletasks()
        menu.tk_popup(button.winfo_rootx(), max(0, button.winfo_rooty() - menu.winfo_reqheight() - 4))
        return "break"

    button.configure(command=show, state="normal" if shutil.which("wmctrl") else "disabled")
    parent.bind("<Control-Shift-space>", show)
    if workspace is not parent:
        workspace.bind("<Control-Shift-space>", show)
