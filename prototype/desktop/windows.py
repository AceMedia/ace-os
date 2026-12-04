"""Window listing and activation through the EWMH window manager."""
from concurrent.futures import ThreadPoolExecutor
import os
import re
import shutil
import subprocess
import tkinter as tk
from . import launcher, panel_colours
from . import theme as t


def query(client_list=None):
    if client_list is None:
        client_list = subprocess.check_output(
            ["xprop", "-root", "-notype", "_NET_CLIENT_LIST"], text=True, timeout=2)
    items = []
    for window_id in re.findall(r"0x[0-9a-f]+", client_list):
        properties = subprocess.run(
            ["xprop", "-id", window_id, "-notype", "_NET_WM_NAME", "WM_NAME", "_NET_WM_WINDOW_TYPE"],
            capture_output=True, text=True, timeout=2, check=False).stdout
        if any(kind in properties for kind in ("_NET_WM_WINDOW_TYPE_DOCK", "_NET_WM_WINDOW_TYPE_DESKTOP")):
            continue
        titles = re.findall(r'^(?:_NET_WM_NAME|WM_NAME) = "(.*)"$', properties, re.MULTILINE)
        if titles and titles[0] not in {"Applications", "Ace AIO OS Desktop"}:
            items.append((window_id, titles[0]))
    return items


def query_activity():
    root = subprocess.check_output(
        ["xprop", "-root", "-notype", "_NET_CLIENT_LIST", "_NET_ACTIVE_WINDOW"],
        text=True, timeout=2)
    properties = dict(line.split(" = ", 1) for line in root.splitlines() if " = " in line)
    active = re.search(r"0x[0-9a-f]+", properties.get("_NET_ACTIVE_WINDOW", ""))
    return query(properties.get("_NET_CLIENT_LIST", "")), active[0] if active else None


def activate(window_id):
    subprocess.Popen(["wmctrl", "-ia", window_id],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def window_icon(frame, window_id, ink):
    """Read a small EWMH icon, falling back to a title initial."""
    try:
        result = subprocess.check_output(
            ["xprop", "-id", window_id, "-f", "_NET_WM_ICON", "32c", " = $0+",
             "_NET_WM_ICON"], text=True, timeout=1)
        raw = result.partition("=")[2].strip()
        if not re.fullmatch(r"[0-9, ]+", raw):
            return None
        values = [int(number) for number in raw.split(",")]
        icons = []
        offset = 0
        while offset + 2 < len(values):
            width, height = values[offset:offset + 2]
            end = offset + 2 + width * height
            if not (width and height) or end > len(values):
                break
            icons.append((width, height, offset + 2))
            offset = end
        if not icons:
            return None
        width, height, offset = min(icons, key=lambda item: abs(max(item[:2]) - 24))
        icon = tk.PhotoImage(master=frame, width=24, height=24)
        scale = 24 / max(width, height)
        scaled_width, scaled_height = max(1, round(width * scale)), max(1, round(height * scale))
        for y in range(scaled_height):
            for x in range(scaled_width):
                colour = values[offset + (y * height // scaled_height) * width + x * width // scaled_width]
                alpha = colour >> 24
                luminance = ((colour >> 16 & 255) * 3 + (colour >> 8 & 255) * 6 + (colour & 255)) // 10
                threshold = (0, 128, 192, 64)[(y % 2) * 2 + x % 2]
                if alpha >= 128 and luminance + 64 > threshold:
                    icon.put(ink, ((24 - scaled_width) // 2 + x, (24 - scaled_height) // 2 + y))
        return icon
    except (OSError, ValueError, subprocess.SubprocessError):
        return None



def watch_root(widget, properties, callback):
    """Watch EWMH changes on one X11 connection, with no polling subprocesses."""
    try:
        process = subprocess.Popen(["stdbuf", "-oL", "xprop", "-root", "-spy", *properties],
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError:
        return False
    stream = process.stdout
    os.set_blocking(stream.fileno(), False)

    def ready(source, _):
        try:
            data = os.read(source.fileno(), 16384)
        except BlockingIOError:
            return
        if data:
            callback()
        else:
            widget.tk.deletefilehandler(source)
            source.close()
            process.poll()

    def close(event):
        if event.widget is widget and not stream.closed:
            widget.tk.deletefilehandler(stream)
            stream.close()
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()

    widget.tk.createfilehandler(stream, tk.READABLE, ready)
    widget.bind("<Destroy>", close, add="+")
    return True

def taskbar(frame, context, preferences, status):
    shown = None
    icons = {}
    window_buttons = {}
    last_focus = None
    pending = poll = None
    active = None
    items = []
    interval = 1500
    executor = ThreadPoolExecutor(max_workers=1)
    future = None
    requested = False

    def request(_=None):
        nonlocal pending
        if pending is not None:
            frame.after_cancel(pending)
        pending = frame.after(85, refresh)

    def refresh():
        nonlocal pending, future, requested, poll
        pending = None
        if future is not None:
            requested = True
            return
        future = executor.submit(query_activity)
        poll = frame.after(50, harvest)

    def harvest():
        nonlocal future, requested, pending, poll, items, active
        if not future.done():
            poll = frame.after(50, harvest)
            return
        poll = None
        try:
            items, active = future.result()
        except (OSError, subprocess.SubprocessError):
            # Keep the last list if X reports a transient error while changing screens.
            pass
        future = None
        render()
        if pending is None:
            pending = frame.after(0 if requested else interval, refresh)
        requested = False

    def render(_=None):
        nonlocal shown, last_focus
        vertical = getattr(frame, "ace_vertical", False)
        layout = getattr(frame, "ace_layout", "Left")
        icon_only = getattr(frame, "ace_icon_only", False)
        capacity = frame.winfo_height() // 30 if vertical else frame.winfo_width() // (36 if icon_only else 128)
        pins = tuple(preferences.values["taskbar_pins"][:capacity])
        visible = items[:min(12, capacity - len(pins))]
        focused = active
        surface, ink, hover, divider, accent, accent_ink = getattr(frame, "ace_colours", None) or panel_colours.palette(t.PANEL)
        state = (pins, visible, vertical, layout, icon_only, surface, ink, hover, divider, accent, accent_ink)

        def paint(button, window_id, title):
            selected = window_id == focused
            foreground = accent_ink if selected else ink
            key = (window_id, foreground)
            if key not in icons:
                icons[key] = window_icon(frame, window_id, foreground)
            icon = icons[key]
            label = title if len(title) <= 14 else title[:13] + "…"
            if icon_only:
                label = "" if icon else title[:1].upper()
            button.configure(text=label, image=icon or "", bg=accent if selected else surface, fg=foreground)
            if icon_only and icon:
                button.configure(width=36)

        if state == shown and focused != last_focus:
            for window_id in {last_focus, focused} & window_buttons.keys():
                button, title = window_buttons[window_id]
                paint(button, window_id, title)
            last_focus = focused
            return
        if state != shown:
            window_buttons.clear()
            for child in frame.winfo_children():
                child.destroy()
            for key in list(icons):
                if key[0] not in {window_id for window_id, _ in items}:
                    del icons[key]
            group = tk.Frame(frame, bg=surface)
            group.bind("<ButtonRelease-3>", context)
            group.pack(expand=True, fill="x" if vertical else "y",
                       anchor="center" if layout != "Left" else ("n" if vertical else "w"))
            def open_pin(name):
                app = next((app for app in launcher.available_apps() if app[0] == name), None)
                if app is None:
                    status.set(f"{name} is no longer available. Right-click to remove the pin.")
                else:
                    launcher.launch_app(app, status, None)

            def separator():
                rule = tk.Frame(group, bg=divider, width=1, height=1)
                rule.bind("<ButtonRelease-3>", context)
                rule.pack(side="top" if vertical else "left", fill="x" if vertical else "y")

            for name in pins:
                icon = launcher.tile_icon(group, name, ink)
                button = tk.Button(group, text="" if icon_only else name[:14], image=icon,
                                   compound="left", font=(t.BODY, 11), padx=8, pady=2,
                                   bg=surface, fg=ink, activebackground=hover,
                                   activeforeground=panel_colours.readable(hover, ink, 4.5),
                                   borderwidth=0, highlightthickness=0, relief="flat",
                                   command=lambda name=name: open_pin(name))
                button.ace_image = icon
                for sequence in ("<ButtonRelease-3>", "<Shift-F10>", "<Menu>"):
                    button.bind(sequence, lambda event, name=name: context(event, pinned=name))
                button.pack(side="top" if vertical else "left", fill="x" if vertical else "y")
                separator()
            for window_id, title in visible:
                button = tk.Button(group, compound="left", font=(t.BODY, 11), padx=10, pady=2,
                                   activebackground=hover, activeforeground=panel_colours.readable(hover, ink, 4.5),
                                   borderwidth=0, highlightthickness=0, relief="flat",
                                   command=lambda key=window_id: activate(key))
                window_buttons[window_id] = button, title
                paint(button, window_id, title)
                for sequence in ("<ButtonRelease-3>", "<Shift-F10>", "<Menu>"):
                    button.bind(sequence, lambda event, key=window_id: context(event, key))
                button.pack(side="top" if vertical else "left", fill="x" if vertical else "y")
                separator()
            shown = state
            last_focus = focused

    def stop(event):
        if event.widget is frame:
            for timer in (pending, poll):
                if timer is not None:
                    frame.after_cancel(timer)
            executor.shutdown(wait=False, cancel_futures=True)

    frame.bind("<Destroy>", stop, add="+")
    if watch_root(frame, ("_NET_CLIENT_LIST", "_NET_ACTIVE_WINDOW"), request):
        interval = 5000
    frame.bind("<Configure>", render, add="+")
    frame.bind("<<AceTaskbarLayout>>", render, add="+")
    request()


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
        from .panel import popup_position

        preferences = getattr(workspace, "ace_appearance", None)
        edge = preferences.values["taskbar_edge"] if preferences is not None else "bottom"
        x, y = popup_position(parent, edge, menu.winfo_reqwidth(), menu.winfo_reqheight())
        menu.tk_popup(x, y)
        return "break"

    button.configure(command=show, state="normal" if shutil.which("wmctrl") else "disabled")
    parent.bind("<Control-Shift-space>", show)
    if workspace is not parent:
        workspace.bind("<Control-Shift-space>", show)
