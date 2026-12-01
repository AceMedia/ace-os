"""Full-screen pixel effects for the Ace X11 session."""
import ctypes as c
import math
import time
import tkinter as tk

from . import theme as t
from .chrome import Rectangle, x11


class XImage(c.Structure):
    _fields_ = [
        ("width", c.c_int), ("height", c.c_int), ("xoffset", c.c_int), ("format", c.c_int),
        ("data", c.c_void_p), ("byte_order", c.c_int), ("bitmap_unit", c.c_int),
        ("bitmap_bit_order", c.c_int), ("bitmap_pad", c.c_int), ("depth", c.c_int),
        ("bytes_per_line", c.c_int), ("bits_per_pixel", c.c_int),
        ("red_mask", c.c_ulong), ("green_mask", c.c_ulong), ("blue_mask", c.c_ulong),
    ]


def capture(root, core, display, width, height):
    core.XDefaultRootWindow.argtypes = [c.c_void_p]
    core.XDefaultRootWindow.restype = c.c_ulong
    core.XGetImage.argtypes = [c.c_void_p, c.c_ulong, c.c_int, c.c_int, c.c_uint, c.c_uint, c.c_ulong, c.c_int]
    core.XGetImage.restype = c.POINTER(XImage)
    core.XDestroyImage.argtypes = [c.POINTER(XImage)]
    # Some rootless X servers do not expose the framebuffer to XGetImage.
    # Restore the process-wide handler before interacting with Tk again.
    core.XSetErrorHandler.argtypes = [c.c_void_p]
    core.XSetErrorHandler.restype = c.c_void_p
    ignore = c.CFUNCTYPE(c.c_int, c.c_void_p, c.c_void_p)(lambda *_: 0)
    previous = core.XSetErrorHandler(c.cast(ignore, c.c_void_p))
    try:
        image = core.XGetImage(display, core.XDefaultRootWindow(display), 0, 0, width, height,
                               c.c_ulong(-1), 2)
    finally:
        core.XSetErrorHandler(previous)
    if not image:
        return None
    try:
        pixels = image.contents
        if (pixels.bits_per_pixel, pixels.byte_order, pixels.red_mask, pixels.green_mask, pixels.blue_mask) != (
            32, 0, 0xff0000, 0xff00, 0xff
        ):
            return None
        rgb = bytearray(width * height * 3)
        for y in range(height):
            row = c.string_at(pixels.data + y * pixels.bytes_per_line, width * 4)
            start, end = y * width * 3, (y + 1) * width * 3
            rgb[start:end:3], rgb[start+1:end:3], rgb[start+2:end:3] = row[2::4], row[1::4], row[0::4]
        return tk.PhotoImage(master=root, data=f"P6\n{width} {height}\n255\n".encode() + rgb, format="PPM")
    finally:
        core.XDestroyImage(image)


def screenshot(root):
    libraries = x11()
    if libraries is None or root.tk.call("tk", "windowingsystem") != "x11":
        return None
    core, _ = libraries
    display = core.XOpenDisplay(None)
    if not display:
        return None
    try:
        return capture(root, core, display, root.winfo_screenwidth(), root.winfo_screenheight())
    except tk.TclError:
        return None
    finally:
        core.XCloseDisplay(display)


BAYER = (
    (0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5),
)


def ripple(root, origin, change):
    if getattr(root, "ace_theme_transition", None) is not None:
        return
    libraries = x11()
    if libraries is None or root.tk.call("tk", "windowingsystem") != "x11":
        change()
        return
    core, shape = libraries
    display = core.XOpenDisplay(None)
    if not display:
        change()
        return
    if not shape.XShapeQueryExtension(display, c.byref(c.c_int()), c.byref(c.c_int())):
        core.XCloseDisplay(display)
        change()
        return
    core.XFlush.argtypes = [c.c_void_p]
    width, height = root.winfo_screenwidth(), root.winfo_screenheight()
    old_colour = t.BG
    try:
        photo = capture(root, core, display, width, height)
    except tk.TclError:
        photo = None
    screen = tk.Toplevel(root, bg=old_colour)
    root.ace_theme_transition = screen
    screen.overrideredirect(True)
    screen.attributes("-topmost", True)
    screen.geometry(f"{width}x{height}+0+0")
    backdrop = tk.Canvas(screen, bg=old_colour, highlightthickness=0)
    backdrop.pack(fill="both", expand=True)
    if photo is not None:
        backdrop.create_image(0, 0, image=photo, anchor="nw")
        backdrop.image = photo
    screen.update_idletasks()
    window = int(screen.wm_frame(), 0)
    # Keep the visual layer above the dock while handing pointer input to the live desktop.
    shape.XShapeCombineRectangles(display, window, 2, 0, 0, None, 0, 0, 0)
    screen.lift()
    ox, oy = origin
    cell = 8 if width * height <= 3840 * 2160 else 12
    feather = 128
    far = max(math.hypot(x - ox, y - oy) for x in (0, width) for y in (0, height)) + feather
    distances = [
        [math.hypot(x + cell / 2 - ox, y + cell / 2 - oy)
         for x in range(0, width, cell)]
        for y in range(0, height, cell)
    ]

    def close(event):
        if event.widget is screen:
            root.ace_theme_transition = None
            core.XCloseDisplay(display)

    screen.bind("<Destroy>", close)
    try:
        change()
        # Keep a colour fallback stable on displays without a readable root image.
        backdrop.configure(bg=old_colour)
    except Exception:
        screen.destroy()
        raise
    screen.lift()
    start = time.monotonic()
    wave_colours = ("#f39510", "#ffd165", "#a98bff") if t.mode == "dark" else ("#b3501b", "#dc8218", "#8056cb")

    def frame():
        progress = min(1, (time.monotonic() - start) / 1.7)
        if progress >= 1:
            screen.destroy()
            return
        radius = far * (2 * progress ** 2 if progress < .5 else 1 - 2 * (1 - progress) ** 2)
        stripes = []
        backdrop.delete("wave")
        for row, samples in enumerate(distances):
            y = row * cell
            band = min(cell, height - y)
            start_x = None
            for column, distance in enumerate(samples):
                order = BAYER[row % 4][column % 4]
                edge = radius - distance
                x = column * cell
                if edge < order * feather / 16:
                    if start_x is None:
                        start_x = x
                    continue
                if start_x is not None:
                    stripes.append(Rectangle(start_x, y, x - start_x, band))
                    start_x = None
                # Let coloured sparks trail the reveal across the already updated desktop.
                if edge < feather and order < (1 - edge / feather) * 5:
                    dot = min(4, width - x, band)
                    stripes.append(Rectangle(x, y, dot, dot))
                    backdrop.create_rectangle(x, y, x + dot, y + dot,
                                              fill=wave_colours[(row + column) % 3], outline="", tags="wave")
            if start_x is not None:
                stripes.append(Rectangle(start_x, y, width - start_x, band))
        regions = (Rectangle * len(stripes))(*stripes)
        shape.XShapeCombineRectangles(display, window, 0, 0, 0, regions, len(regions), 0, 0)
        core.XFlush(display)
        screen.after(25, frame)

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
