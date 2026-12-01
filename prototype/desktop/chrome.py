"""Rounded native frames for Ace application windows on X11."""
import ctypes as c
from functools import lru_cache
from math import isqrt
import tkinter as tk


class Rectangle(c.Structure):
    _fields_ = [("x", c.c_short), ("y", c.c_short),
                ("width", c.c_ushort), ("height", c.c_ushort)]


@lru_cache(maxsize=1)
def x11():
    try:
        core = c.CDLL("libX11.so.6")
        shape = c.CDLL("libXext.so.6")
    except OSError:
        return None
    core.XOpenDisplay.argtypes = [c.c_char_p]
    core.XOpenDisplay.restype = c.c_void_p
    core.XCloseDisplay.argtypes = [c.c_void_p]
    core.XGetGeometry.argtypes = [c.c_void_p, c.c_ulong, c.POINTER(c.c_ulong),
                                 c.POINTER(c.c_int), c.POINTER(c.c_int)] + [c.POINTER(c.c_uint)] * 4
    shape.XShapeQueryExtension.argtypes = [c.c_void_p, c.POINTER(c.c_int), c.POINTER(c.c_int)]
    shape.XShapeCombineRectangles.argtypes = [c.c_void_p, c.c_ulong, c.c_int, c.c_int, c.c_int,
                                             c.POINTER(Rectangle), c.c_int, c.c_int, c.c_int]
    shape.XShapeCombineMask.argtypes = [c.c_void_p, c.c_ulong, c.c_int, c.c_int, c.c_int, c.c_ulong, c.c_int]
    return core, shape


def rounded_rectangles(width, height, radius):
    for y in range(radius):
        inset = radius - isqrt(radius * radius - (radius - y - 1) ** 2)
        yield Rectangle(inset, y, width - 2 * inset, 1)
        yield Rectangle(inset, height - y - 1, width - 2 * inset, 1)
    yield Rectangle(0, radius, width, height - 2 * radius)


def rounded_frame(window, radius):
    """Clip the window manager's outer frame and keep maximised windows square."""
    libraries = x11()
    if libraries is None or window.tk.call("tk", "windowingsystem") != "x11":
        return
    core, shape = libraries
    pending = None
    applied = None

    def update():
        nonlocal pending, applied
        pending = None
        if not window.winfo_ismapped():
            return
        frame = int(window.wm_frame(), 0)
        # Until the WM has reparented this client, Tk reports its own X id.
        if not frame or frame == window.winfo_id():
            return
        display = core.XOpenDisplay(None)
        if not display:
            return
        try:
            if not shape.XShapeQueryExtension(display, c.byref(c.c_int()), c.byref(c.c_int())):
                return
            root = c.c_ulong()
            x, y = c.c_int(), c.c_int()
            width, height, border, depth = (c.c_uint() for _ in range(4))
            if not core.XGetGeometry(display, frame, c.byref(root), c.byref(x), c.byref(y),
                                     c.byref(width), c.byref(height), c.byref(border), c.byref(depth)):
                return
            maximised = (width.value >= window.winfo_screenwidth() - 2 or
                         height.value >= window.winfo_screenheight() - 2)
            limit = min(radius(), width.value // 2, height.value // 2)
            state = frame, width.value, height.value, maximised, limit
            if state == applied:
                return
            if maximised or not limit:
                shape.XShapeCombineMask(display, frame, 0, 0, 0, 0, 0)
            else:
                rows = tuple(rounded_rectangles(width.value, height.value, limit))
                rectangles = (Rectangle * len(rows))(*rows)
                shape.XShapeCombineRectangles(display, frame, 0, 0, 0, rectangles, len(rows), 0, 0)
            applied = state
        finally:
            core.XCloseDisplay(display)

    def schedule(event):
        nonlocal pending
        if event.widget is window:
            if pending is not None:
                window.after_cancel(pending)
            pending = window.after(65, update)

    def cleanup(event):
        if event.widget is window and pending is not None:
            window.after_cancel(pending)

    window.bind("<<AceWindowStyle>>", schedule, add="+")
    window.bind("<Map>", schedule, add="+")
    window.bind("<Configure>", schedule, add="+")
    window.bind("<Destroy>", cleanup, add="+")
