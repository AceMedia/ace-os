"""Ace taskbar, app menu placement and edge docking."""
from collections import deque
from datetime import datetime
import re
import shutil
import subprocess
from time import monotonic
import tkinter as tk
from tkinter import font as tkfont

from .calendar_applet import open_calendar
from . import capture, feedback, launcher, notifications, panel_colours, settings, theme as t
from .battery import Battery
from .network_panel import Indicator
from .volume_panel import Volume
from .theme_icon import ThemeIcon
from .windows import activate, switcher, taskbar, watch_root

EDGES = ("bottom", "top", "left", "right")
LAYOUTS = ("Left", "Centred", "Dashboard")


def dock(root):
    if not all(shutil.which(tool) for tool in ("xprop", "xrandr", "xwininfo")):
        return root
    window = tk.Toplevel(root)
    window.title("Ace Panel")
    window.attributes("-type", "dock", "-topmost", True)
    window.resizable(False, False)
    window.geometry(f"{root.winfo_screenwidth()}x40+0-0")
    return window


def screen_size(window):
    size = getattr(window._root(), "ace_screen_size", None)
    return size if size is not None else (window.winfo_screenwidth(), window.winfo_screenheight())


def popup_position(window, edge, width, height):
    x, y = window.winfo_rootx(), window.winfo_rooty()
    if edge == "left":
        x += window.winfo_width() + 5
    elif edge == "right":
        x -= width + 5
    elif edge == "top":
        y += window.winfo_height() + 5
    else:
        y -= height + 5
    screen_width, screen_height = screen_size(window)
    return (max(0, min(x, screen_width - width)),
            max(0, min(y, screen_height - height)))


def start_icon(widget):
    # Skully's yellow brain plume, bone skull and red eyes from AceMedia's original art.
    image = tk.PhotoImage(master=widget, width=32, height=32)
    sprite = (
        ".....oooooo.....",
        "....oyYYYYyo....",
        "...oyYyYYyYYo...",
        "...oYYyYYYYYo...",
        "...oyYYopYYyo...",
        "....oYoppoYo....",
        ".....opbppo.....",
        "....obpbbpbo....",
        "...ossbbbbsso...",
        "...osSSSSSSso...",
        "...oSKKSSKKSo...",
        "...oSKRSSRKSo...",
        "....oSsKKsSo....",
        "....oSSSSSSo....",
        ".....oooooo.....",
        "................",
    )
    colours = {
        "o": "#171018", "y": "#a86414", "Y": "#ffe255", "p": "#d89428",
        "b": "#f5ba34", "s": "#a5a5a6", "S": "#f4eade", "K": "#201822",
        "k": "#66545c", "R": "#ff574a",
    }
    for y, row in enumerate(sprite):
        for x, pixel in enumerate(row):
            if pixel in colours:
                image.put(colours[pixel], to=(2 * x, 2 * y, 2 * x + 2, 2 * y + 2))
    # Draw four separate teeth at native pixel resolution.
    for left in (10, 13, 16, 19):
        image.put(colours["S"], to=(left, 27, left + 2, 30))
    return image


def build(root, toggle, show_desktop, desktop, open_task_manager=None):
    bar = tk.Frame(root, bg=t.PANEL)
    bar.pack(fill="x" if root is desktop else "both", expand=root is not desktop)
    icon = start_icon(bar)
    start_slot = tk.Frame(bar, width=40, height=40, bd=0, highlightthickness=0)
    start_slot.pack_propagate(False)
    start = tk.Button(start_slot, text="Start", image=icon, width=40, height=40, command=toggle,
                      bg=t.LINE, activebackground=t.BG, padx=0, pady=0, borderwidth=0, highlightthickness=0, relief="flat", takefocus=True)
    start.pack(fill="both", expand=True)
    start.image = icon

    preferences = getattr(desktop, "ace_appearance", None)
    pixels = tk.Canvas(bar, bd=0, highlightthickness=0)
    menu = tk.Menu(bar, tearoff=False)
    root.ace_panel_context = menu

    def context(event, window_id=None, pinned=None):
        menu.delete(0, "end")
        surface, ink, _, _, accent, accent_ink = panel_colours.palette(preferences.values["taskbar_colour"] or t.PANEL)
        menu.configure(bg=surface, fg=ink, activebackground=accent, activeforeground=accent_ink)
        if window_id is not None:
            menu.add_command(label="Switch to window", command=lambda: activate(window_id))
            menu.add_command(label="Close window", command=lambda: subprocess.Popen(["wmctrl", "-ic", window_id]))
            menu.add_separator()
        if pinned is not None:
            menu.add_command(label="Unpin from taskbar",
                             command=lambda: launcher.toggle_pin(preferences, desktop.ace_status, pinned))
            menu.add_separator()
        menu.add_command(label="Taskbar settings", command=lambda: settings.open_settings(desktop, getattr(desktop, "ace_persistent", False), "Taskbar"))
        menu.add_checkbutton(label="Auto-hide taskbar", variable=auto_hide,
                             command=lambda: preferences.update("autohide", auto_hide.get()))
        auto_hide.set(preferences.values["autohide"])
        if event.type == tk.EventType.KeyPress:
            control = event.widget
            menu.update_idletasks()
            x = min(control.winfo_rootx(), bar.winfo_screenwidth() - menu.winfo_reqwidth())
            y = control.winfo_rooty() - menu.winfo_reqheight()
            if y < 0:
                y = control.winfo_rooty() + control.winfo_height()
            menu.tk_popup(max(0, x), max(0, y))
        else:
            menu.tk_popup(event.x_root, event.y_root)
        return "break"

    def bind_context(control):
        for sequence in ("<ButtonRelease-3>", "<Shift-F10>", "<Menu>"):
            control.bind(sequence, context)

    auto_hide = tk.BooleanVar(master=bar)
    if preferences is not None:
        bind_context(bar)
        bind_context(pixels)
        bind_context(start)
    clock_group = tk.Frame(bar, bg=t.PANEL)
    clock_font = tkfont.Font(root=clock_group, family=t.BODY, size=-23)
    date_font = tkfont.Font(root=clock_group, family=t.PIXEL, size=-8)
    clock = tk.Canvas(clock_group, bg=t.PANEL, borderwidth=0, highlightthickness=0, takefocus=True)
    clock.pack()
    clock_ink, date_ink = t.ORANGE, t.INK
    show_date = False
    stamp = None

    def draw_clock(now):
        nonlocal stamp
        twelve = preferences is not None and preferences.values.get("clock_12h", False)
        time = now.strftime("%I:%M %p").lstrip("0") if twelve else now.strftime("%H:%M")
        label = now.strftime("%d %b").upper() if show_date else ""
        state = time, label, clock_ink, date_ink
        if state == stamp:
            return
        stamp = state
        width = clock_font.measure(time)
        time_height = clock_font.metrics("ascent")
        date_height = date_font.metrics("linespace") if label else 0
        clock.configure(width=width, height=time_height + date_height + 2)
        clock.delete("all")
        clock.create_text(0, -2, anchor="nw", text=time, fill=clock_ink, font=clock_font)
        if label:
            widths = [date_font.measure(char) for char in label]
            gap = max(0, width - sum(widths)) / max(1, len(label) - 1)
            x = 0
            for char, glyph_width in zip(label, widths):
                clock.create_text(x, time_height - 1, anchor="nw", text=char, fill=date_ink, font=date_font)
                x += glyph_width + gap

    def calendar_clicked(_):
        edge = preferences.values["taskbar_edge"] if preferences is not None else "bottom"
        open_calendar(root, desktop, clock, edge, popup_position)
        return "break"

    for sequence in ("<ButtonRelease-1>", "<Return>", "<space>"):
        clock.bind(sequence, calendar_clicked)
    network = Indicator(bar, desktop, preferences)
    volume = Volume(bar, desktop, preferences)
    battery = Battery(bar, volume.button, preferences)
    notes = deque(maxlen=30)
    actions = [start]
    tasks = None
    notice = grip = theme_button = feedback_button = capture_button = None
    if preferences is not None:
        grip = tk.Label(bar, text="⣿", font=(t.BODY, 12), bg=t.PANEL, fg=t.MUTED,
                        cursor="fleur", padx=9, pady=0)
        bind_context(grip)
        bind_context(clock_group)
        bind_context(clock)
        bar.ace_grip = grip

        def button(label, action=None):
            return tk.Button(bar, text=label, command=action, bg=t.BG, fg=t.INK,
                             padx=10, pady=0, relief="flat", borderwidth=0, highlightthickness=0)

        def shortcut(label, pixels, action=None):
            control = button(label, action)
            image = tk.PhotoImage(master=bar, width=28, height=28)
            for y, row in enumerate(pixels):
                for x, pixel in enumerate(row):
                    if pixel == "#":
                        image.put(t.INK, to=(3 * x + 2, 3 * y + 2, 3 * x + 5, 3 * y + 5))
            control.configure(image=image, width=36)
            bind_context(control)
            control.image = image
            return control

        monitor = shortcut("Task Manager", (
            "........", "......#.", "......#.", "...#..#.",
            "...#..#.", "#..#..#.", "#..#..#.", "########"), open_task_manager)
        desk = shortcut("Show desktop", (
            "########", "#......#", "#......#", "#......#",
            "#......#", "########", "...##...", "..####.."), show_desktop)
        windows = shortcut("Switch windows", (
            "..######", "..#....#", "######.#", "#....#.#",
            "#....###", "#....#..", "######..", "........"))
        actions = [start, monitor, desk, windows]
        switcher(root, windows, desktop)
        tasks = tk.Frame(bar, bg=t.PANEL)
        taskbar(tasks, context, preferences, desktop.ace_status)
        bind_context(tasks)

        notice = shortcut("Notices", (
            "...##...", "..#..#..", "..#..#..", "..#..#..",
            ".#....#.", "########", "...##...", "........"), lambda: notifications.open_sidebar(root, desktop, preferences, notes, popup_position))
        notice.configure(compound="left")
        feedback_button = shortcut("Report Ace feedback", (
            "########", "#......#", "#..##..#", "#..##..#",
            "#......#", "########", "..##....", "..#....."), lambda: feedback.open_feedback(desktop, preferences))
        capture_button = shortcut("Capture", (
            "........", "...##...", ".######.", "##....##",
            "#..##..#", "#..##..#", "##....##", ".######."))
        media = capture.Capture(desktop, preferences, capture_button)
        capture_button.configure(command=media.open)
        root.ace_capture = media
        theme_button = button("Switch theme")
        theme_icon = ThemeIcon(theme_button, t.mode)
        theme_button.configure(image=theme_icon.image, width=36,
                               command=lambda: preferences.switch_theme(theme_button))
        bind_context(theme_button)
        desktop.ace_status.trace_add("write", lambda *_: notes.appendleft(desktop.ace_status.get()))

    dividers = [tk.Frame(bar, bd=0, highlightthickness=0) for _ in actions]
    if preferences is not None:
        for divider in dividers:
            bind_context(divider)
    previous = None

    def arrange(edge):
        nonlocal previous, clock_ink, date_ink, show_date
        show_notice = preferences is not None and preferences.values["notifications"]
        show_feedback = preferences is not None and preferences.values["tester_mode"]
        show_theme = theme_button is not None and preferences.values["taskbar_theme"]
        show_capture = capture_button is not None and (preferences.values["taskbar_capture"] or media.recording)
        show_date = preferences is not None and preferences.values["show_date"]
        layout = preferences.values["taskbar_layout"] if preferences is not None else "Left"
        icon_only = preferences is not None and preferences.values["taskbar_icons_only"]
        colour = preferences.values["taskbar_colour"] if preferences is not None else ""
        surface = colour or t.PANEL
        pins = tuple(preferences.values["taskbar_pins"]) if preferences is not None else ()
        state = (edge, pins, show_notice, show_feedback, show_theme, show_capture, show_date,
                 layout, icon_only, surface, t.mode)
        if state == previous:
            return
        previous = state
        colours = panel_colours.palette(surface)
        _, ink, hover, divider_colour, accent, _ = colours
        hover_ink = panel_colours.readable(hover, ink, 4.5)
        vertical = edge in {"left", "right"}
        for child in bar.winfo_children():
            child.pack_forget()
        leading, trailing = ("top", "bottom") if vertical else ("left", "right")
        cross = "x" if vertical else "y"
        for divider in dividers:
            divider.configure(bg=divider_colour, width=1, height=1)
        bar.configure(bg=surface)
        clock_group.configure(bg=surface)
        clock.configure(bg=surface)
        clock_ink, date_ink = accent, ink
        pixels.configure(bg=surface, width=3 if vertical else 1, height=1 if vertical else 3)
        pixels.pack(side=("left" if edge == "right" else "right") if vertical else ("bottom" if edge == "top" else "top"),
                    fill="y" if vertical else "x")

        def dither(_=None):
            pixels.delete("all")
            for position in range(0, pixels.winfo_height() if vertical else pixels.winfo_width(), 8):
                row = (position // 8) % 2
                x, y = (row, position) if vertical else (position, row)
                pixels.create_rectangle(x, y, x + 1, y + 1, fill=accent, outline="")

        pixels.bind("<Configure>", dither)
        dither()
        for control in [*actions, notice, feedback_button, capture_button]:
            if control is None:
                continue
            control.configure(bg=surface, fg=ink, activebackground=hover, activeforeground=hover_ink)
            if control is not start:
                source = control.image
                for y in range(source.height()):
                    for x in range(source.width()):
                        if not source.transparency_get(x, y):
                            source.put(ink, to=(x, y))
        for action, divider in zip(actions, dividers):
            if action is start:
                start_slot.configure(bg=divider_colour)
                start.configure(bg=panel_colours.mix(surface, ink, 0.08), activebackground=hover)
                start_slot.pack(side=leading)
            else:
                action.pack(side=leading, fill=cross)
            divider.pack(side=leading, fill=cross)
        if grip is not None:
            grip.configure(bg=surface, fg=divider_colour)
            grip.pack(side=trailing, fill=cross)
        clock_group.pack(side=trailing, padx=5)
        volume.style(*colours)
        volume.button.pack(side=trailing, fill=cross)
        battery.style(*colours)
        network.style(*colours)
        network.button.pack(side=trailing, fill=cross)
        gap = {"pady": 4} if vertical else {"padx": 4}
        if show_theme:
            theme_button.configure(bg=surface, fg=ink, activebackground=hover, activeforeground=hover_ink)
            theme_icon.show(t.mode, ink)
            theme_button.pack(side=trailing, fill=cross, **gap)
        if show_capture:
            capture_button.pack(side=trailing, fill=cross, **gap)
        if show_feedback:
            feedback_button.pack(side=trailing, fill=cross, **gap)
        if show_notice:
            notice.pack(side=trailing, fill=cross, **gap)
        if tasks is not None:
            tasks.ace_vertical = vertical
            tasks.ace_layout = layout
            tasks.ace_colours = colours
            tasks.configure(bg=surface)
            tasks.ace_icon_only = icon_only or layout == "Dashboard"
            tasks.pack(side=leading, fill="both", expand=True)
            tasks.event_generate("<<AceTaskbarLayout>>")

    notice_count = None

    def tick():
        nonlocal notice_count
        now = datetime.now()
        arrange(preferences.values["taskbar_edge"] if preferences is not None else "bottom")
        draw_clock(now)
        if notice is not None and notice_count != len(notes):
            notice_count = len(notes)
            notice.configure(text=str(notice_count) if notice_count else "")
        clock.after(1000, tick)

    if preferences is not None:
        def swap_colours(_):
            arrange(preferences.values["taskbar_edge"])
            draw_clock(datetime.now())

        desktop.bind("<<AceThemeChanged>>", swap_colours, add="+")
    tick()
    bar.ace_arrange = arrange
    return bar


def reserve(window, bar, appearance, desktop):
    """Reserve the selected panel edge and move the panel when its handle is dragged."""
    geometry = reservation = None
    depth = target = origin = 0
    transition = keep_until = 0.0
    window_id = None
    dimensions = screen_size(desktop)
    desktop.ace_screen_size = dimensions
    drag = None
    grip = bar.ace_grip

    def distances(x, y):
        width, height = dimensions
        return {"left": x, "right": width - x, "top": y, "bottom": height - y}

    def begin(event):
        nonlocal drag
        drag = event.x_root, event.y_root
        event.widget.grab_set()

    def finish(event):
        nonlocal drag
        if drag is None:
            return
        event.widget.grab_release()
        distance = abs(event.x_root - drag[0]) + abs(event.y_root - drag[1])
        drag = None
        if distance >= 16:
            gaps = distances(event.x_root, event.y_root)
            edge = min(gaps, key=gaps.get)
            if gaps[edge] <= 80:
                appearance.update("taskbar_edge", edge)
                position(reschedule=False)

    def update_screen():
        nonlocal dimensions
        try:
            display = subprocess.check_output(["xrandr", "--current"], text=True, timeout=2)
            size = re.search(r"current (\d+) x (\d+)", display)
            if size and (current := tuple(map(int, size.groups()))) != dimensions:
                dimensions = desktop.ace_screen_size = current
                desktop.geometry(f"{current[0]}x{current[1]}+0+0")
                position(reschedule=False)
        except (OSError, subprocess.SubprocessError):
            pass

    def reconcile_screen():
        update_screen()
        window.after(12000, reconcile_screen)

    def position(reschedule=True):
        nonlocal geometry, reservation, window_id, depth, target, origin, transition, keep_until
        delay = 65
        try:
            if not window.winfo_ismapped():
                return
            width, height = dimensions
            edge = appearance.values["taskbar_edge"]
            bar.ace_arrange(edge)
            side = edge in {"left", "right"}
            full = 140 if side else max(36, bar.winfo_reqheight())
            auto = appearance.values["autohide"]
            now = monotonic()
            same_edge = geometry is not None and geometry[0] == edge
            reveal = True
            if auto:
                capture_session = getattr(window, "ace_capture", None)
                menu_open = appearance.keep_taskbar_open() or any(
                    popup is not None and popup.winfo_exists() and popup.winfo_ismapped()
                    for popup in (getattr(window, "ace_window_menu", None),
                                  getattr(window, "ace_notifications", None),
                                  getattr(window, "ace_calendar", None),
                                  getattr(window, "ace_volume_popup", None),
                                  getattr(window, "ace_battery_menu", None),
                                  getattr(window, "ace_network_menu", None),
                                  getattr(window, "ace_panel_context", None),
                                  getattr(capture_session, "menu", None)))
                near = distances(*window.winfo_pointerxy())[edge]
                reveal = (drag is not None or menu_open or getattr(capture_session, "recording", False)
                          or near <= (full if same_edge and target == full else 3))
            else:
                delay = 250
            if reveal:
                keep_until = now + 0.25
            wanted = full if reveal or (same_edge and now < keep_until) else 3

            if not same_edge:
                depth = target = wanted
            elif wanted != target:
                origin, target, transition = depth, wanted, now
                if target == full:
                    window.lift()
            if depth != target:
                progress = min(1.0, (now - transition) / 0.18)
                depth = round(origin + (target - origin) * (1 - (1 - progress) ** 2))
                delay = 16

            state = (edge, width, height, depth, full)
            if state != geometry:
                if geometry is None:
                    bar.pack_forget()
                x = width - depth if edge == "right" else 0
                y = height - depth if edge == "bottom" else 0
                window.geometry(f"{depth if side else width}x{height if side else depth}+{x}+{y}")
                # Clip a fixed-size bar at the edge as it slides. Its controls keep
                # their normal sizes and never reflow into the three-pixel handle.
                bar.place(x=depth-full if edge == "left" else 0,
                          y=depth-full if edge == "top" else 0,
                          width=full if side else width, height=height if side else full)
                shadow = getattr(desktop, "ace_panel_shadow", None)
                if shadow:
                    shadow(edge, depth)
                geometry = state

            reserved = 0 if auto else full
            new_reservation = (edge, width, height, reserved)
            if reservation != new_reservation:
                if window_id is None:
                    info = subprocess.check_output(["xwininfo", "-name", window.title()], text=True, timeout=2)
                    match = re.search(r"Window id: (0x[0-9a-f]+)", info)
                    if match is None:
                        return
                    window_id = match[1]
                strut = [0] * 12
                index = ("left", "right", "top", "bottom").index(edge)
                strut[index] = reserved
                strut[5 + 2 * index] = (height if side else width) - 1
                subprocess.run(["xprop", "-id", window_id, "-f", "_NET_WM_STRUT_PARTIAL", "32c",
                                "-set", "_NET_WM_STRUT_PARTIAL", ", ".join(map(str, strut))],
                               check=True, timeout=2)
                reservation = new_reservation
                desktop.ace_panel_reserved = edge, reserved
                desktop.event_generate("<<AcePanelReservation>>", when="tail")
        except (OSError, subprocess.SubprocessError):
            pass
        finally:
            if reschedule:
                window.after(delay, position)

    for handle in (grip, bar):
        handle.bind("<ButtonPress-1>", begin)
        handle.bind("<ButtonRelease-1>", finish)
    watch_root(window, ("_NET_DESKTOP_GEOMETRY",), update_screen)
    reconcile_screen()
    position()
