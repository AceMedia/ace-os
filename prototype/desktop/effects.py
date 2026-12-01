"""Full-screen pixel effects for the Ace X11 session."""
import ctypes as c
import math
import time
import tkinter as tk

from . import theme as t


class Rectangle(c.Structure):
    _fields_ = [("x", c.c_short), ("y", c.c_short),
                ("width", c.c_ushort), ("height", c.c_ushort)]


def ripple(root, origin, change):
    try:
        x11 = c.CDLL("libX11.so.6")
        shape = c.CDLL("libXext.so.6")
    except OSError:
        change()
        return
    x11.XOpenDisplay.restype = c.c_void_p
    x11.XOpenDisplay.argtypes = [c.c_char_p]
    x11.XFlush.argtypes = [c.c_void_p]
    x11.XCloseDisplay.argtypes = [c.c_void_p]
    shape.XShapeQueryExtension.argtypes = [c.c_void_p, c.POINTER(c.c_int), c.POINTER(c.c_int)]
    shape.XShapeCombineRectangles.argtypes = [
        c.c_void_p, c.c_ulong, c.c_int, c.c_int, c.c_int, c.POINTER(Rectangle),
        c.c_int, c.c_int, c.c_int,
    ]
    display = x11.XOpenDisplay(None)
    if not display:
        change()
        return
    if not shape.XShapeQueryExtension(display, c.byref(c.c_int()), c.byref(c.c_int())):
        x11.XCloseDisplay(display)
        change()
        return
    old_colour = t.BG
    screen = tk.Toplevel(root, bg=old_colour)
    width, height = root.winfo_screenwidth(), root.winfo_screenheight()
    screen.overrideredirect(True)
    screen.attributes("-topmost", True)
    screen.geometry(f"{width}x{height}+0+0")
    screen.update_idletasks()
    window = int(str(screen.tk.call("wm", "frame", screen._w)), 0)
    ox, oy = origin
    far = max(math.hypot(x - ox, y - oy) for x in (0, width) for y in (0, height)) + 24
    try:
        change()
        screen.configure(bg=old_colour)
    except Exception:
        screen.destroy()
        x11.XCloseDisplay(display)
        raise
    start = time.monotonic()

    def frame():
        progress = min(1, (time.monotonic() - start) / .48)
        if progress >= 1:
            screen.destroy()
            x11.XCloseDisplay(display)
            return
        radius = far * (2 * progress ** 2 if progress < .5 else 1 - 2 * (1 - progress) ** 2)
        stripes = []
        for y in range(0, height, 7):
            dy = y + 3 - oy
            depth = radius ** 2 - dy ** 2
            band = min(7, height - y)
            if depth <= 0:
                stripes.append(Rectangle(0, y, width, band))
                continue
            reach = max(0, math.sqrt(depth) + ((y * 17) % 23) - 11)
            left = max(0, min(width, int(ox - reach)))
            right = max(0, min(width, int(ox + reach)))
            if left:
                stripes.append(Rectangle(0, y, left, band))
            if right < width:
                stripes.append(Rectangle(right, y, width - right, band))
        regions = (Rectangle * len(stripes))(*stripes)
        shape.XShapeCombineRectangles(display, window, 0, 0, 0, regions, len(regions), 0, 0)
        x11.XFlush(display)
        screen.after(24, frame)

    frame()


def screensaver(root):
    screen = tk.Toplevel(root, bg=t.BG)
    screen.attributes("-fullscreen", True)
    screen.attributes("-topmost", True)
    canvas = tk.Canvas(screen, bg=t.BG, highlightthickness=0)
    canvas.pack(fill="both", expand=True)
    frame = 0

    def advance():
        nonlocal frame
        frame += 1
        canvas.delete("pixels")
        width, height = canvas.winfo_width(), canvas.winfo_height()
        for col, x in enumerate(range(0, width, 21)):
            lead = (col * 67 + frame * (3 + col % 6)) % (height + 180)
            for tail in range(12):
                y = lead - tail * 14
                if y >= 0 and (col + tail * 3) % 7 < 4:
                    colour = (t.ORANGE, t.LIME, t.CYAN, t.VIOLET)[(col // 5) % 4] if tail < 3 else t.LINE
                    canvas.create_rectangle(x, y, x + 4, y + 4, fill=colour, outline="", tags="pixels")
        canvas.create_text(width // 2, height // 2, text="ACE AIO OS", font=(t.PIXEL, 24),
                           fill=t.INK, tags="pixels")
        screen.after(75, advance)

    for event in ("<KeyPress>", "<ButtonPress>", "<Motion>"):
        screen.after(350, lambda key=event: screen.bind(key, lambda _: screen.destroy()))
    screen.focus_force()
    advance()
